"""LangGraph shared state for the grievance workflow.

All agents read from and write to this single typed state.
Agents never call each other directly; LangGraph controls routing.
"""

from typing import TypedDict, List, Dict, Optional, Any


class GrievanceGraphState(TypedDict, total=False):
    """Shared typed state carried through every graph node.

    Keep minimal and typed. Never store secrets, raw access tokens,
    or unnecessary personal information in checkpoints.
    """

    # Identity
    grievance_id: str
    citizen_id: str

    # Intake outputs
    original_text: str
    original_language: str
    normalized_text_en: str
    category_id: Optional[str]
    location: Dict[str, Any]

    # Sensitivity signals (one-way ratchet)
    sensitive: bool
    keyword_sensitive: bool
    model_sensitive_signal: bool
    identity_hiding: bool

    # Policy
    policy_route: str
    policy_version: str

    # Retrieval & duplicates (reuses the same embedding)
    embedding_ref: Optional[str]
    retrieved_cases: List[Dict[str, Any]]
    duplicate_candidates: List[Dict[str, Any]]

    # Priority & SLA
    priority_result: Dict[str, Any]
    sla_result: Dict[str, Any]

    # Human review
    human_review_id: Optional[str]

    # Actions
    action_results: List[Dict[str, Any]]

    # Observability & errors
    warnings: List[str]
    trace_id: Optional[str]
    llm_calls_used: int

    # Extension fields
    injection_flags: List[str]
    sentiment: Optional[str]
    ai_summary: Optional[str]
    missing_answers: List[str]
