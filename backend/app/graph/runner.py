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

    Returns the intake output shape: language, English text, category
    candidate, location, severity hints, sentiment, summary, sensitivity
    signal, policy answers, missing fields.
    """
    from app.agents.llm_based.intake import intake_extraction

    return await intake_extraction(
        text=input.get("text", ""),
        language=input.get("language", "en"),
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
