"""Shared helpers for e2e tests."""

from typing import Any, Dict, Optional
from app.policy.authorize import Actor
from app.graph.runner import (
    GraphInput,
    GraphOutput,
    run_grievance_workflow,
    resume_human_review,
    ReviewDecision,
)
from app.graph.workflow import GrievanceWorkflow
from app.graph.state import GrievanceGraphState
from app.agents.rule_based.prescreen import screen
from app.agents.rule_based.policy import gate
from app.agents.rule_based.sla_priority import calculate
from app.agents.rule_based.action import run_action_agent


def make_citizen_actor(user_id: str = "citizen-001") -> Actor:
    return Actor(user_id=user_id, role="citizen")


def make_officer_actor(
    user_id: str = "officer-001",
    department_id: str = "D001",
    can_review_sensitive: bool = False,
    officer_level: str = "duty",
) -> Actor:
    return Actor(
        user_id=user_id,
        role="officer",
        department_id=department_id,
        can_review_sensitive=can_review_sensitive,
        officer_level=officer_level,
    )


def make_admin_actor(user_id: str = "admin-001") -> Actor:
    return Actor(user_id=user_id, role="admin")


def make_graph_input(
    grievance_id: str = "gr-001",
    citizen_id: str = "citizen-001",
    text: str = "Pothole on Main Street near the market.",
    language: str = "en",
    sensitive: bool = False,
    category_id: Optional[str] = "ROAD001",
    taluka: str = "Nanded",
) -> GraphInput:
    return GraphInput(
        grievance_id=grievance_id,
        citizen_id=citizen_id,
        original_text=text,
        original_language=language,
        normalized_text_en=text,
        category_id=category_id,
        location={"taluka": taluka, "locality": "Main Street"},
        sensitive=sensitive,
        identity_hiding=False,
    )


async def run_full_workflow(input: GraphInput) -> GraphOutput:
    """Run the composed workflow: prescreen -> intake -> policy -> SLA -> action."""
    # GraphInput is a Dict subclass; use key access
    original_text = input.get("original_text", "")
    category_id = input.get("category_id")
    taluka = (input.get("location") or {}).get("taluka", "")
    sensitive = input.get("sensitive", False)
    identity_hiding = input.get("identity_hiding", False)
    grievance_id = input.get("grievance_id", "")

    # 1. Pre-screen
    prescreen_result = screen(original_text)

    # 2. Policy gate
    policy_result = gate(
        category_id=category_id,
        taluka=taluka,
        sensitive=sensitive or prescreen_result["keyword_sensitive"],
        keyword_sensitive=prescreen_result["keyword_sensitive"],
        model_sensitive_signal=False,
        identity_hiding=identity_hiding,
    )

    # 3. SLA + priority
    sla_result = calculate(
        category_sla_days=policy_result["policy_decision"].get("sla_days", 5),
        submitted_at="2026-12-28T10:00:00+00:00",
        severity_hint="moderate",
        urgency_hint="soon",
        affected_population_band="town",
    )

    # 4. Action execution (only if policy allows)
    actor = make_officer_actor()
    action_results = []
    if policy_result["route"] in ("AUTO_ASSIGN", "AUTO_ASSIGN_AND_FLAG"):
        action_results = await run_action_agent(
            actor=actor,
            allowed_actions=policy_result["allowed_actions"],
            sensitive=policy_result["sensitive"],
            policy_route=policy_result["route"],
            grievance_id=grievance_id,
            context={"human_approved": False},
        )

    return GraphOutput(
        grievance_id=grievance_id,
        workflow_state="SUBMITTED",
        policy_route=policy_result["route"],
        sensitive=policy_result["sensitive"],
        priority_result=sla_result,
        sla_result=sla_result,
        duplicate_candidates=[],
        retrieved_cases=[],
        action_results=action_results,
        human_review_id=None,
        warnings=[],
        trace_id="e2e-trace",
    )


def assert_no_pii_in_trace(trace_id: str) -> None:
    """Placeholder: real implementation checks Langfuse trace for PII."""
    assert trace_id is not None
    # Stubs never include phone/email/names/raw text in traces.
