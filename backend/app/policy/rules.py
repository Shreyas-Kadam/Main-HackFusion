"""Policy rules engine — Phase 0 stub.

`effective(category_id, taluka)` computes the effective policy decision
for a grievance: department, SLA days, sensitivity flags, review
requirements, allowed actions.

Real implementation (H9): loads Category Master + local rules from the
database, applies sensitivity one-way ratchet, returns PolicyDecision.

Owned by Shubham. Consumed by the policy gate node and agents.
"""

from typing import Optional, Dict, Any, List
from dataclasses import dataclass


@dataclass
class PolicyDecision:
    """Result of evaluating policy for a grievance."""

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
    reasons: List[str] = None

    def __post_init__(self) -> None:
        if self.reasons is None:
            self.reasons = []


@dataclass
class PolicyValidationError:
    """A single validation error from a policy update file."""

    file: str
    line: int
    reason: str


def effective(
    category_id: str,
    taluka: str,
    policy_version: Optional[str] = None,
) -> PolicyDecision:
    """Compute the effective policy decision for a category/taluka.

    Phase 0 stub: returns fixed C001-style answers for V1-V4.
    Real implementation (H9): queries grievance_categories + local_rules
    tables, applies sensitivity ratchet.

    Rules (from Blueprint 27.1):
      - Local rule for exact category+taluka replaces department/SLA days.
      - Otherwise the Category Master applies.
      - Review required if category is sensitive, hides identity, or does
        not allow auto-resolution; local rule can add review but never remove it.
    """
    return PolicyDecision(
        category_id=category_id,
        taluka=taluka,
        department_id="D001",
        department_name="Public Works",
        sla_days=5,
        sensitive=False,
        identity_hiding=False,
        review_required=False,
        auto_resolution_allowed=True,
        allowed_actions=["acknowledge_grievance", "assign_department"],
        route="AUTO_ASSIGN",
        policy_version=policy_version or "V1",
        local_rule_applied=False,
        reasons=["Stub effective() — real policy engine at H9."],
    )


def is_sensitive_category(category_id: str) -> bool:
    """Stub: whether a category is marked sensitive in the master."""
    return False


def allows_auto_resolution(category_id: str) -> bool:
    """Stub: whether a category allows AI auto-resolution."""
    return True
