"""Graph runner contract — Phase 0 stub.

Akash wires the API to these three functions. They are stubs that return
valid-shaped outputs so the frontend and API can be built against real
contracts before the real graph is implemented.

Real implementation due: H16 (Shubham).
Until then: stub graph returns a fixed GraphOutput through the API.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from app.graph.state import GrievanceGraphState


# ---------------------------------------------------------------------------
# Shared contract types (formalised in docs/contracts/ and backend/app/schemas/
# once frozen). Defined here so Phase 0 can compile without cross-owner waits.
# ---------------------------------------------------------------------------

class IntakeTurnInput(Dict[str, Any]):
    """Input to a single conversational intake turn."""

    def __init__(
        self,
        session_id: str,
        citizen_id: str,
        message: str,
        language: str = "en",
        draft: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__()
        self["session_id"] = session_id
        self["citizen_id"] = citizen_id
        self["message"] = message
        self["language"] = language
        self["draft"] = draft or {}


class IntakeTurnOutput(Dict[str, Any]):
    """Output of a single conversational intake turn."""

    def __init__(
        self,
        session_id: str,
        extracted_fields: Optional[Dict[str, Any]] = None,
        missing_fields: Optional[List[str]] = None,
        clarification_question: Optional[str] = None,
        sensitivity_signal: bool = False,
        trace_id: Optional[str] = None,
    ) -> None:
        super().__init__()
        self["session_id"] = session_id
        self["extracted_fields"] = extracted_fields or {}
        self["missing_fields"] = missing_fields or []
        self["clarification_question"] = clarification_question
        self["sensitivity_signal"] = sensitivity_signal
        self["trace_id"] = trace_id


class GraphInput(Dict[str, Any]):
    """Input to the full grievance workflow graph."""

    def __init__(
        self,
        grievance_id: str,
        citizen_id: str,
        original_text: str,
        original_language: str,
        normalized_text_en: str,
        category_id: Optional[str] = None,
        location: Optional[Dict[str, Any]] = None,
        sensitive: bool = False,
        identity_hiding: bool = False,
        policy_version: Optional[str] = None,
    ) -> None:
        super().__init__()
        self["grievance_id"] = grievance_id
        self["citizen_id"] = citizen_id
        self["original_text"] = original_text
        self["original_language"] = original_language
        self["normalized_text_en"] = normalized_text_en
        self["category_id"] = category_id
        self["location"] = location or {}
        self["sensitive"] = sensitive
        self["identity_hiding"] = identity_hiding
        self["policy_version"] = policy_version


class GraphOutput(Dict[str, Any]):
    """Output of the full grievance workflow graph."""

    def __init__(
        self,
        grievance_id: str,
        workflow_state: str = "SUBMITTED",
        policy_route: str = "AUTO_ASSIGN",
        sensitive: bool = False,
        priority_result: Optional[Dict[str, Any]] = None,
        sla_result: Optional[Dict[str, Any]] = None,
        duplicate_candidates: Optional[List[Dict[str, Any]]] = None,
        retrieved_cases: Optional[List[Dict[str, Any]]] = None,
        action_results: Optional[List[Dict[str, Any]]] = None,
        human_review_id: Optional[str] = None,
        warnings: Optional[List[str]] = None,
        trace_id: Optional[str] = None,
    ) -> None:
        super().__init__()
        self["grievance_id"] = grievance_id
        self["workflow_state"] = workflow_state
        self["policy_route"] = policy_route
        self["sensitive"] = sensitive
        self["priority_result"] = priority_result or {}
        self["sla_result"] = sla_result or {}
        self["duplicate_candidates"] = duplicate_candidates or []
        self["retrieved_cases"] = retrieved_cases or []
        self["action_results"] = action_results or []
        self["human_review_id"] = human_review_id
        self["warnings"] = warnings or []
        self["trace_id"] = trace_id


class ReviewDecision(Dict[str, Any]):
    """Decision from an authorised human reviewer."""

    def __init__(
        self,
        grievance_id: str,
        reviewer_id: str,
        decision: str,  # "approve" | "modify" | "request_info"
        reason: str,
        modified_fields: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__()
        self["grievance_id"] = grievance_id
        self["reviewer_id"] = reviewer_id
        self["decision"] = decision
        self["reason"] = reason
        self["modified_fields"] = modified_fields or {}


# ---------------------------------------------------------------------------
# Stub implementations (Phase 0). Replace with real graph at H16.
# ---------------------------------------------------------------------------

async def run_intake_turn(input: IntakeTurnInput) -> IntakeTurnOutput:
    """Stub: returns a fixed intake turn output.

    Real implementation (Deepesh, H9): LLM intake extraction via the gateway.
    """
    return IntakeTurnOutput(
        session_id=input["session_id"],
        extracted_fields={
            "category_id": None,
            "location": {},
            "summary": "Stub intake extraction — replace at H9.",
        },
        missing_fields=[],
        clarification_question=None,
        sensitivity_signal=False,
        trace_id="stub-trace-intake",
    )


async def run_grievance_workflow(input: GraphInput) -> GraphOutput:
    """Stub: returns a fixed graph output.

    Real implementation (Shubham, H16): LangGraph workflow with all agent nodes.
    """
    return GraphOutput(
        grievance_id=input["grievance_id"],
        workflow_state="SUBMITTED",
        policy_route="AUTO_ASSIGN",
        sensitive=input["sensitive"],
        priority_result={"priority": "P3", "score": 50, "risk_band": "LOW"},
        sla_result={"sla_days": 5, "due_at": None, "breach_risk": 0.0},
        duplicate_candidates=[],
        retrieved_cases=[],
        action_results=[],
        human_review_id=None,
        warnings=["Stub graph — real workflow replaces this at H16."],
        trace_id="stub-trace-workflow",
    )


async def resume_human_review(
    grievance_id: str,
    decision: ReviewDecision,
) -> GraphOutput:
    """Stub: resumes the graph after an authorised human review decision.

    Real implementation (Shubham, H16): LangGraph checkpoint resume.
    """
    return GraphOutput(
        grievance_id=grievance_id,
        workflow_state="IN_REVIEW",
        policy_route="HUMAN_REVIEW",
        sensitive=False,
        action_results=[
            {
                "tool": "human_review_resumed",
                "decision": decision["decision"],
                "reason": decision["reason"],
                "reviewer_id": decision["reviewer_id"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ],
        warnings=["Stub resume — real checkpoint resume replaces this at H16."],
        trace_id="stub-trace-resume",
    )
