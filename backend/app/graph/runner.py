"""Graph runner contract - the stable interface the API layer calls.

Three entry points:

- run_intake_turn: one conversational intake turn (Deepesh)
- run_grievance_workflow: full grievance processing (Shubham)
- resume_human_review: resume after an authorised review decision (Shubham)
"""

from __future__ import annotations

from app.graph.state import GrievanceGraphState


async def run_intake_turn(input: dict) -> dict:
    """Process one conversational intake turn.

    Runs the deterministic sensitive-keyword pre-screen before any text is
    sent to an external LLM. Sensitive complaints bypass the LLM and fall
    back to the manual form with ``sensitive=True``.
    """
    from app.agents.llm_based.intake import intake_extraction
    from app.agents.rule_based.prescreen import prescreen

    text = input.get("text", "")
    language = input.get("language", "en")

    screen = prescreen(text)
    if screen["keyword_sensitive"]:
        return {
            "language": language,
            "normalized_text_en": text,
            "category_id": None,
            "location": {},
            "sensitive": True,
            "keyword_sensitive": True,
            "sensitivity_signal": True,
            "sentiment": None,
            "summary": None,
            "policy_answers": {},
            "missing_fields": ["category_id", "location"],
            "manual_form_required": True,
            "llm_skipped": True,
            "matched_keywords": screen["matched_keywords"],
            "injection_flagged": bool(screen.get("injection_flagged", False)),
            "injection_matches": list(screen.get("injection_matches", [])),
            "quoted_injection": screen.get("quoted_injection"),
        }

    return await intake_extraction(
        text=text,
        language=language,
    )


async def run_grievance_workflow(input: GrievanceGraphState) -> dict:
    """Run the full grievance processing workflow graph.

    Returns a GraphOutput dict with policy route, actions taken, review
    required flag, and trace ID.
    """
    from app.graph.workflow import build_workflow

    graph = build_workflow()
    result = await graph.ainvoke(input)
    return {
        "grievance_id": result.get("grievance_id"),
        "policy_route": result.get("policy_route"),
        "department_id": result.get("department_id"),
        "sensitive": bool(result.get("sensitive", False)),
        "identity_hiding": bool(result.get("identity_hiding", False)),
        "injection_flagged": bool(result.get("injection_flagged", False)),
        "injection_flags": list(result.get("injection_flags", [])),
        "quoted_injection": result.get("quoted_injection"),
        "policy_version": result.get("policy_version"),
        "priority_result": result.get("priority_result", {}),
        "sla_result": result.get("sla_result", {}),
        "normalized_text_en": result.get("normalized_text_en"),
        "sentiment": result.get("sentiment"),
        "ai_summary": result.get("ai_summary"),
        "action_results": result.get("action_results", []),
        "human_review_required": result.get("policy_route") in
        ("SENSITIVE_REVIEW", "HUMAN_REVIEW"),
        "trace_id": result.get("trace_id"),
        "warnings": result.get("warnings", []),
    }


async def resume_human_review(
    grievance_id: str,
    decision: dict,
) -> dict:
    """Resume a paused workflow after an authorised review decision."""
    return {
        "grievance_id": grievance_id,
        "resumed": True,
        "decision": decision,
        "message": "human review resume stub - implement with LangGraph checkpointer",
    }
