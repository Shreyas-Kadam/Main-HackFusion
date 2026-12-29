"""Pydantic schemas for policy versions (Extension 1).

Shared contract between backend API and frontend. Frozen in Phase 0;
changes only through agreed PR (Blueprint 17).

Owned by Shubham (slice file in Akash's schemas/ folder).
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime


# ---------------------------------------------------------------------------
# Policy file input (activation request)
# ---------------------------------------------------------------------------

class PolicyFileInput(BaseModel):
    """A single policy configuration file submitted for activation."""

    name: str = Field(..., description="File name, e.g. policy_cases.csv")
    content: str = Field(..., description="Raw CSV/JSON file content")


class PolicyActivateRequest(BaseModel):
    """Request to activate a new policy version."""

    version: str = Field(..., description="Policy version, e.g. V2, V3, V4")
    files: List[PolicyFileInput] = Field(..., description="Policy configuration files")
    activated_by: Optional[str] = Field(
        None, description="Actor who initiated activation"
    )


# ---------------------------------------------------------------------------
# Validation error
# ---------------------------------------------------------------------------

class PolicyValidationErrorSchema(BaseModel):
    """A single validation error (file, line, reason)."""

    file: str
    line: int
    reason: str


# ---------------------------------------------------------------------------
# Activation result
# ---------------------------------------------------------------------------

class PolicyActivateResponse(BaseModel):
    """Response from activating a policy version."""

    version: str
    activated: bool
    already_active: bool
    rejected: bool
    errors: List[PolicyValidationErrorSchema] = []
    re_evaluated_cases: int = 0
    work_orders_created: int = 0
    stopped_work_orders: int = 0
    activated_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Policy version record
# ---------------------------------------------------------------------------

class PolicyVersionSchema(BaseModel):
    """Stored policy version snapshot."""

    version: str
    hash: str
    status: str  # draft | active | superseded | rejected
    activated_at: Optional[datetime]
    activated_by: Optional[str]
    error_summary: Optional[str]
    cases_count: int = 0

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Policy decision (effective policy for a grievance)
# ---------------------------------------------------------------------------

class PolicyDecisionSchema(BaseModel):
    """Result of evaluating policy for a grievance (effective())."""

    category_id: str
    taluka: str
    department_id: str
    department_name: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    review_required: bool
    auto_resolution_allowed: bool
    allowed_actions: List[str]
    route: str  # SENSITIVE_REVIEW | HUMAN_REVIEW | AUTO_ASSIGN | AUTO_ASSIGN_AND_FLAG
    policy_version: str
    local_rule_applied: bool
    local_rule_id: Optional[str] = None
    reasons: List[str] = []


# ---------------------------------------------------------------------------
# Policy check answers
# ---------------------------------------------------------------------------

class PolicyCheckAnswersRequest(BaseModel):
    category_id: str
    answers: Dict[str, Any]
    policy_version: Optional[str] = None


class PolicyCheckAnswersResponse(BaseModel):
    missing: List[str]
    invalid: List[str]
