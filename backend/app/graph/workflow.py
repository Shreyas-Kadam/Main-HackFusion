"""LangGraph workflow definition — Phase 0 stub.

Defines the graph structure (nodes, edges, conditional routing) that
LangGraph will execute. Real implementation at H16 (Shubham).

Nodes map to the agent split in Blueprint section 5.1:
- prescreen (rule-based, Shubham)
- intake (LLM-based, Deepesh)
- policy (rule-based, Shubham)
- retrieval (embedding-based, Deepesh)
- duplicate (rule-based, Deepesh)
- sla_priority (rule-based, Shubham)
- action (rule-based, Shubham)
- human_review (pause/resume, Shubham)
"""

from typing import Any, Dict, Optional

from app.graph.state import GrievanceGraphState
from app.graph.runner import GraphOutput


class GrievanceWorkflow:
    """Wrapper around the compiled LangGraph.

    Phase 0 stub: exposes build() and run() signatures that Akash's
    workflow worker can call. Returns a fixed GraphOutput until the
    real graph is compiled at H16.
    """

    def __init__(self) -> None:
        self._compiled = None

    def build(self) -> "GrievanceWorkflow":
        """Build (compile) the LangGraph. Stub: no-op until H16."""
        self._compiled = "stub-compiled-graph"
        return self

    async def run(self, input: Dict[str, Any]) -> GraphOutput:
        """Run the workflow for one grievance.

        Stub: delegates to the stub graph runner.
        Real: executes the compiled LangGraph with checkpoints.
        """
        from app.graph.runner import run_grievance_workflow, GraphInput

        graph_input = GraphInput(
            grievance_id=input["grievance_id"],
            citizen_id=input["citizen_id"],
            original_text=input["original_text"],
            original_language=input.get("original_language", "en"),
            normalized_text_en=input.get("normalized_text_en", ""),
            category_id=input.get("category_id"),
            location=input.get("location"),
            sensitive=input.get("sensitive", False),
            identity_hiding=input.get("identity_hiding", False),
            policy_version=input.get("policy_version"),
        )
        return await run_grievance_workflow(graph_input)

    async def resume(
        self,
        grievance_id: str,
        decision: Dict[str, Any],
    ) -> GraphOutput:
        """Resume a paused workflow after a human review decision."""
        from app.graph.runner import ReviewDecision, resume_human_review

        review_decision = ReviewDecision(
            grievance_id=grievance_id,
            reviewer_id=decision["reviewer_id"],
            decision=decision["decision"],
            reason=decision["reason"],
            modified_fields=decision.get("modified_fields"),
        )
        return await resume_human_review(grievance_id, review_decision)

    def node_routing(self, state: GrievanceGraphState) -> str:
        """Conditional routing logic between graph nodes.

        Stub routing: always returns "action".
        Real: policy gate decides between ACTION_TOOLS and HUMAN_REVIEW.
        """
        if state.get("sensitive"):
            return "human_review"
        return "action"
