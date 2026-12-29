"""Graph node stubs — Phase 0.

Each node is an async function that takes GrievanceGraphState and returns
a partial state update. Real implementations replace these at H9-H16.

Owned by Shubham (rule-based nodes) and Deepesh (LLM-based nodes).
Stubs live here so the workflow can be wired before agents are built.
"""

from typing import Any, Dict

from app.graph.state import GrievanceGraphState


async def prescreen_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Sensitive keyword pre-screen (rule-based, 0 model calls).

    Sets keyword_sensitive and sensitive flags. If flagged, routes to
    manual form (no chat/embedding calls).
    """
    return {
        "keyword_sensitive": False,
        "sensitive": state.get("sensitive", False),
        "warnings": state.get("warnings", []) + ["prescreen stub — replace at H9."],
    }


async def intake_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Intake extraction (LLM-based, max 2 chat calls).

    Owned by Deepesh. Returns normalized text, category candidate,
    location, sensitivity signal, missing fields.
    """
    return {
        "normalized_text_en": state.get("original_text", ""),
        "category_id": state.get("category_id"),
        "location": state.get("location", {}),
        "model_sensitive_signal": False,
        "missing_answers": state.get("missing_answers", []),
        "llm_calls_used": state.get("llm_calls_used", 0) + 1,
        "warnings": state.get("warnings", []) + ["intake stub — replace at H9."],
    }


async def policy_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Policy and safety gate (rule-based, 0 model calls).

    Combines sensitivity signals, loads department/SLA from Category Master,
    returns policy_route: SENSITIVE_REVIEW | HUMAN_REVIEW | AUTO_ASSIGN | AUTO_ASSIGN_AND_FLAG.
    """
    sensitive = (
        state.get("sensitive", False)
        or state.get("keyword_sensitive", False)
        or state.get("model_sensitive_signal", False)
    )
    route = "SENSITIVE_REVIEW" if sensitive else "AUTO_ASSIGN"
    return {
        "sensitive": sensitive,
        "identity_hiding": state.get("identity_hiding", False),
        "policy_route": route,
        "warnings": state.get("warnings", []) + ["policy stub — replace at H9."],
    }


async def retrieval_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Case retrieval via embeddings (1 embedding call, no chat).

    Owned by Deepesh. Returns top-k similar historical cases.
    """
    return {
        "retrieved_cases": state.get("retrieved_cases", []),
        "embedding_ref": state.get("embedding_ref"),
        "warnings": state.get("warnings", []) + ["retrieval stub — replace at H16."],
    }


async def duplicate_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Duplicate detection (rule-based, reuses the vector).

    Owned by Deepesh. Returns candidate IDs, scores, reasons.
    Never deletes or merges grievances.
    """
    return {
        "duplicate_candidates": state.get("duplicate_candidates", []),
        "warnings": state.get("warnings", []) + ["duplicate stub — replace at H16."],
    }


async def sla_priority_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Priority and SLA risk (rule-based, 0 model calls).

    Owned by Shubham. Returns priority, due date, risk band, explanation.
    """
    return {
        "priority_result": {"priority": "P3", "score": 50, "risk_band": "LOW"},
        "sla_result": {"sla_days": 5, "due_at": None, "breach_risk": 0.0},
        "warnings": state.get("warnings", []) + ["sla_priority stub — replace at H16."],
    }


async def human_review_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Human-review pause (LangGraph checkpoint).

    Pauses the graph. Resumes only on authorised reviewer decision.
    """
    return {
        "workflow_state": "IN_REVIEW",
        "warnings": state.get("warnings", []) + ["human_review stub — replace at H16."],
    }


async def action_node(state: GrievanceGraphState) -> Dict[str, Any]:
    """Action execution (rule-based, allow-listed tools).

    Owned by Shubham. Maps policy_route to allow-listed actions, each
    re-checking identity, role, department, idempotency.
    """
    return {
        "action_results": state.get("action_results", []),
        "warnings": state.get("warnings", []) + ["action stub — replace at H16."],
    }
