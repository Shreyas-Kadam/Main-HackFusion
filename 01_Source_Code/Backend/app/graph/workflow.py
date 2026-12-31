"""LangGraph workflow definition: nodes, edges, conditional routing.

The graph orchestrates the agent pipeline defined in section 4.3 of the
blueprint:

  prescreen → intake → policy → RAG → duplicate → SLA → policy gate →
  [action tools | human review] → timeline/audit/notify → live updates

Node implementations live in app/graph/nodes.py.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.graph.nodes import (
    action_node,
    duplicate_node,
    human_review_node,
    intake_node,
    policy_gate_node,
    policy_node,
    prescreen_node,
    retrieval_node,
    sla_priority_node,
)
from app.graph.state import GrievanceGraphState


def _route_after_policy_gate(state: GrievanceGraphState) -> str:
    """Route sensitive or review-required cases to human_review; otherwise action."""
    route = state.get("policy_route", "HUMAN_REVIEW")
    if route in ("SENSITIVE_REVIEW", "HUMAN_REVIEW"):
        return "human_review"
    return "action"


def build_workflow():
    """Build and return the compiled LangGraph workflow."""
    builder = StateGraph(GrievanceGraphState)

    builder.add_node("prescreen", prescreen_node)
    builder.add_node("intake", intake_node)
    builder.add_node("policy", policy_node)
    builder.add_node("retrieval", retrieval_node)
    builder.add_node("duplicate", duplicate_node)
    builder.add_node("sla_priority", sla_priority_node)
    builder.add_node("policy_gate", policy_gate_node)
    builder.add_node("action", action_node)
    builder.add_node("human_review", human_review_node)

    builder.set_entry_point("prescreen")
    builder.add_edge("prescreen", "intake")
    builder.add_edge("intake", "policy")
    builder.add_edge("policy", "retrieval")
    builder.add_edge("retrieval", "duplicate")
    builder.add_edge("duplicate", "sla_priority")
    builder.add_edge("sla_priority", "policy_gate")
    builder.add_conditional_edges(
        "policy_gate",
        _route_after_policy_gate,
        {"human_review": "human_review", "action": "action"},
    )
    builder.add_edge("action", END)
    builder.add_edge("human_review", END)

    return builder.compile()
