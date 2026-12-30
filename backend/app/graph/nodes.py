"""Graph node implementations.

Each node is an async function that takes GrievanceGraphState and returns an
updated state.  Real implementations integrate:

- Shubham: prescreen, policy, duplicate, sla_priority, action, human_review
- Deepesh: intake, retrieval
- Langfuse tracing: every node
- Socket.IO events: key transitions
"""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError

from app.agents.llm_based.intake import intake_extraction
from app.agents.llm_based.retrieval import retrieve_historical_cases
from app.agents.rule_based.duplicate import find_duplicates
from app.agents.rule_based.policy import effective_policy
from app.agents.rule_based.prescreen import prescreen
from app.agents.rule_based.sla_priority import calculate_priority_and_sla
from app.graph.state import GrievanceGraphState
from app.llm.safety import detect_prompt_injection
from app.observability.tracing import end_span, start_span
from app.realtime.events import emit_event

logger = logging.getLogger(__name__)


async def _emit(grievance_id: str, event_type: str, payload: dict) -> None:
    """Best-effort Socket.IO event emission (never crashes the graph)."""
    try:
        await emit_event(
            room=f"grievance:{grievance_id}",
            event_type=event_type,
            payload=payload,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        logger.debug("Socket emit skipped for grievance %s: %s", grievance_id, exc)


async def prescreen_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Rule-based sensitive keyword & prompt-injection pre-screen."""
    span = start_span(trace_id=state.get("trace_id", ""), node_name="prescreen", agent_name="rule_based")
    try:
        result = prescreen(state.get("original_text", ""))
        state["keyword_sensitive"] = result["keyword_sensitive"]
        state["model_sensitive_signal"] = False
        state["sensitive"] = state.get("sensitive", False) or result["keyword_sensitive"]
        if result.get("injection_flagged"):
            state["injection_flagged"] = True
            state["injection_flags"] = list(result.get("injection_matches", []))
            state["quoted_injection"] = result.get("quoted_injection")
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {
                "agent": "prescreen",
                "status": "completed",
                "sensitive": state["sensitive"],
                "injection_flagged": bool(state.get("injection_flagged", False)),
            },
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def intake_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """LLM-based intake extraction (Deepesh).

    Skips external LLM invocation when prescreen or prior state has flagged
    the grievance as sensitive.
    """
    span = start_span(trace_id=state.get("trace_id", ""), node_name="intake", agent_name="llm_based")
    try:
        if state.get("sensitive", False) or state.get("keyword_sensitive", False):
            state["sensitive"] = True
            state["warnings"] = state.get("warnings", []) + [
                "intake LLM skipped — sensitive case"
            ]
            await _emit(
                state.get("grievance_id", ""),
                "agent:completed",
                {"agent": "intake", "status": "skipped", "sensitive": True},
            )
            return state

        output = await intake_extraction(
            text=state.get("original_text", ""),
            language=state.get("original_language", "en"),
        )
        state["llm_calls_used"] = state.get("llm_calls_used", 0) + 1
        state["normalized_text_en"] = output.get("normalized_text_en", state.get("original_text", ""))
        if not state.get("category_id") and output.get("category_id"):
            state["category_id"] = output.get("category_id")
        existing_loc = dict(state.get("location") or {})
        extracted_loc = output.get("location") or {}
        if isinstance(extracted_loc, dict):
            for loc_key, loc_val in extracted_loc.items():
                if loc_val and not existing_loc.get(loc_key):
                    existing_loc[loc_key] = loc_val
        state["location"] = existing_loc
        model_signal = bool(output.get("sensitivity_signal", False))
        state["model_sensitive_signal"] = model_signal
        state["sensitivity_signal"] = model_signal
        state["sentiment"] = output.get("sentiment")
        state["ai_summary"] = output.get("summary")
        state["missing_answers"] = output.get("missing_fields", [])
        # Combine sensitivity & injection signals (one-way ratchet)
        state["sensitive"] = bool(
            state.get("sensitive", False)
            or state.get("keyword_sensitive", False)
            or model_signal
        )
        if output.get("injection_flagged"):
            state["injection_flagged"] = True
            existing_flags = list(state.get("injection_flags", []))
            for flag in output.get("injection_matches", []):
                if flag not in existing_flags:
                    existing_flags.append(flag)
            state["injection_flags"] = existing_flags
            if not state.get("quoted_injection"):
                state["quoted_injection"] = output.get("quoted_injection")
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {"agent": "intake", "status": "completed", "category": state.get("category_id")},
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def policy_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Rule-based policy and safety check (Shubham)."""
    span = start_span(trace_id=state.get("trace_id", ""), node_name="policy", agent_name="rule_based")
    try:
        result = await effective_policy(
            category_id=state.get("category_id"),
            taluka=state.get("location", {}).get("taluka") if isinstance(state.get("location"), dict) else None,
            keyword_sensitive=state.get("keyword_sensitive", False),
            model_sensitive_signal=state.get("model_sensitive_signal", False),
            previously_sensitive=state.get("sensitive", False),
            injection_flagged=bool(state.get("injection_flagged", False)),
        )
        state["policy_route"] = result.get("route", "HUMAN_REVIEW")
        state["department_id"] = result.get("department_id")
        if result.get("policy_version"):
            state["policy_version"] = result["policy_version"]
        if result.get("policy_version_id"):
            state["policy_version_id"] = result["policy_version_id"]
        # One-way sensitivity ratchet: never downgrade sensitive=True
        state["sensitive"] = bool(state.get("sensitive", False) or result.get("sensitive", False))
        state["identity_hiding"] = bool(
            state.get("identity_hiding", False) or result.get("identity_hiding", False)
        )
        if result.get("sla_days"):
            state.setdefault("sla_result", {})["sla_days"] = result["sla_days"]
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {
                "agent": "policy",
                "status": "completed",
                "route": state["policy_route"],
                "sensitive": state["sensitive"],
            },
        )
    except (SQLAlchemyError, RuntimeError, OSError):
        state["policy_route"] = "HUMAN_REVIEW"
        state["warnings"] = state.get("warnings", []) + [
            "policy check deferred — database unavailable"
        ]
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def retrieval_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Embedding-based case retrieval (Deepesh) with real pgvector search.

    Skips external embedding generation for sensitive grievances so protected
    citizen text never leaves the backend.
    """
    span = start_span(trace_id=state.get("trace_id", ""), node_name="retrieval", agent_name="llm_based")
    try:
        if state.get("sensitive", False):
            state["retrieved_cases"] = []
            state["warnings"] = state.get("warnings", []) + [
                "retrieval skipped — sensitive case"
            ]
            await _emit(
                state.get("grievance_id", ""),
                "agent:completed",
                {"agent": "rag", "status": "skipped", "cases_found": 0},
            )
            return state

        result = await retrieve_historical_cases(
            text=state.get("original_text", ""),
            category_id=state.get("category_id"),
            top_k=5,
        )
        retrieved_cases = result.get("retrieved_cases", [])
        state["retrieved_cases"] = retrieved_cases
        state["warnings"] = state.get("warnings", []) + result.get("warnings", [])

        retrieved_flagged = False
        existing_flags = list(state.get("injection_flags", []))
        for case in retrieved_cases:
            case_flagged = bool(case.get("injection_flagged", False))
            case_matches = list(case.get("injection_matches", []))
            if not case_flagged:
                scan_text = " ".join(
                    str(case.get(k) or "")
                    for k in (
                        "resolution_summary",
                        "locality",
                        "taluka",
                        "source_case_id",
                        "status",
                    )
                    if case.get(k)
                )
                if scan_text:
                    inj = detect_prompt_injection(scan_text)
                    case_flagged = inj.injection_flagged
                    case_matches = list(inj.injection_matches)
            if case_flagged:
                retrieved_flagged = True
                if "retrieved_case_injection" not in existing_flags:
                    existing_flags.append("retrieved_case_injection")
                for m in case_matches:
                    if m not in existing_flags:
                        existing_flags.append(m)

        if retrieved_flagged:
            state["injection_flagged"] = True
            state["injection_flags"] = existing_flags
            if state.get("policy_route") != "SENSITIVE_REVIEW":
                state["policy_route"] = "HUMAN_REVIEW"
            state["warnings"] = state.get("warnings", []) + [
                "retrieved historical case flagged for prompt injection"
            ]
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {
                "agent": "rag",
                "status": "completed",
                "cases_found": len(state["retrieved_cases"]),
            },
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def duplicate_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Rule-based duplicate detection (Deepesh) with real vector matching.

    Skips embedding generation and candidate lookup for sensitive grievances.
    """
    span = start_span(trace_id=state.get("trace_id", ""), node_name="duplicate", agent_name="rule_based")
    try:
        if state.get("sensitive", False):
            state["duplicate_candidates"] = []
            state["warnings"] = state.get("warnings", []) + [
                "duplicate check skipped — sensitive case"
            ]
            await _emit(
                state.get("grievance_id", ""),
                "agent:completed",
                {"agent": "duplicate", "status": "skipped", "candidates": 0},
            )
            return state

        result = await find_duplicates(
            grievance_id=state.get("grievance_id", ""),
            category_id=state.get("category_id"),
            taluka=state.get("location", {}).get("taluka"),
            locality=state.get("location", {}).get("locality"),
            text=state.get("original_text", ""),
        )
        state["duplicate_candidates"] = result.get("candidates", [])
        state["warnings"] = state.get("warnings", []) + [result.get("reason", "")]
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {
                "agent": "duplicate",
                "status": "completed",
                "decision": result.get("decision"),
                "candidates": len(state["duplicate_candidates"]),
            },
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def sla_priority_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Rule-based priority and SLA risk (Shubham)."""
    from datetime import UTC, datetime

    span = start_span(trace_id=state.get("trace_id", ""), node_name="sla_priority", agent_name="rule_based")
    try:
        sla_days = state.get("sla_result", {}).get("sla_days")
        submitted_at = datetime.now(UTC)
        result = await calculate_priority_and_sla(
            category_id=state.get("category_id"),
            sla_days=sla_days,
            submitted_at=submitted_at,
            severity=state.get("sentiment") or "medium",
        )
        state["priority_result"] = result
        state["sla_result"] = {
            "sla_days": sla_days,
            "risk_band": result.get("risk_band", "LOW"),
            "sla_due_at": result.get("sla_due_at"),
        }
        await _emit(
            state.get("grievance_id", ""),
            "agent:completed",
            {
                "agent": "sla_priority",
                "status": "completed",
                "priority": result.get("priority"),
                "risk_band": result.get("risk_band"),
            },
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def policy_gate_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Final policy gate - route to action or human review."""
    span = start_span(trace_id=state.get("trace_id", ""), node_name="policy_gate", agent_name="rule_based")
    try:
        if state.get("injection_flagged", False) and state.get("policy_route") not in (
            "SENSITIVE_REVIEW",
            "HUMAN_REVIEW",
        ):
            state["policy_route"] = "HUMAN_REVIEW"
        route = state.get("policy_route", "AUTO_ASSIGN")
        if route in ("SENSITIVE_REVIEW", "HUMAN_REVIEW"):
            state["warnings"] = state.get("warnings", []) + [
                f"case requires {route.lower().replace('_', ' ')}"
            ]
        await _emit(
            state.get("grievance_id", ""),
            "policy_gate:completed",
            {"route": route, "sensitive": state.get("sensitive", False)},
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def action_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Rule-based action execution (Shubham)."""
    span = start_span(trace_id=state.get("trace_id", ""), node_name="action", agent_name="rule_based")
    try:
        state["action_results"] = []
        route = state.get("policy_route", "AUTO_ASSIGN")
        if route == "AUTO_ASSIGN" and not state.get("sensitive", False) and not state.get("injection_flagged", False):
            state["action_results"].append(
                {
                    "action": "assign_department",
                    "success": True,
                    "actor_type": "AI_SYSTEM",
                }
            )
        await _emit(
            state.get("grievance_id", ""),
            "action:completed",
            {"actions": state["action_results"]},
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state


async def human_review_node(state: GrievanceGraphState) -> GrievanceGraphState:
    """Human review pause and resume (Shubham)."""
    span = start_span(trace_id=state.get("trace_id", ""), node_name="human_review", agent_name="rule_based")
    try:
        await _emit(
            state.get("grievance_id", ""),
            "review:required",
            {"grievance_id": state.get("grievance_id"), "route": state.get("policy_route")},
        )
    finally:
        end_span(trace_id=state.get("trace_id", ""), span=span, status="completed")
    return state
