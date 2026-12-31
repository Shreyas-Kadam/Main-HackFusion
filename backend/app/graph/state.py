"""LangGraph shared state contract for the grievance workflow."""

from __future__ import annotations

from typing import TypedDict


class GrievanceGraphState(TypedDict, total=False):
    """Shared typed state passed between LangGraph nodes.

    The LLM proposes, deterministic code decides, and authorised backend
    tools execute.  Every node reads and updates this state; LangGraph
    controls execution order, retries and human interrupts.
    """

    grievance_id: str
    citizen_id: str
    original_text: str
    original_language: str
    normalized_text_en: str
    category_id: str | None
    location: dict
    sensitive: bool
    keyword_sensitive: bool
    model_sensitive_signal: bool
    llm_calls_used: int
    identity_hiding: bool
    policy_route: str
    department_id: str | None
    sensitivity_signal: bool
    embedding_ref: str | None
    retrieved_cases: list[dict]
    duplicate_candidates: list[dict]
    priority_result: dict
    sla_result: dict
    human_review_id: str | None
    action_results: list[dict]
    warnings: list[str]
    trace_id: str | None
    policy_version: str
    policy_version_id: str | None
    missing_answers: list[str]
    injection_flagged: bool
    injection_flags: list[str]
    quoted_injection: str | None
    sentiment: str | None
    ai_summary: str | None
