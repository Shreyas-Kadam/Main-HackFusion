"""Policy gate agent — Phase 1.

Rule-based agent with 0 model calls. Checks:
- category exists in the Category Master (never trust model output)
- loads department and SLA from Category Master
- applies sensitive / identity-hiding flags
- applies review requirements and confidence threshold
- returns allowed actions

Sensitivity one-way ratchet:
    effective_sensitive = category_sensitive OR keyword_sensitive
                          OR model_sensitive_signal OR previously_sensitive

Routes: SENSITIVE_REVIEW | HUMAN_REVIEW | AUTO_ASSIGN | AUTO_ASSIGN_AND_FLAG

Owned by Shubham.
"""

from typing import Any, Dict, List, Optional

from app.policy.rules import effective, PolicyDecision


# Confidence threshold — start at 0.75, adjust on evaluation set (Gate 2)
CONFIDENCE_THRESHOLD: float = 0.75


def gate(
    category_id: Optional[str],
    taluka: str,
    sensitive: bool,
    keyword_sensitive: bool,
    model_sensitive_signal: bool,
    identity_hiding: bool,
    confidence: Optional[float] = None,
    policy_version: Optional[str] = None,
    previously_sensitive: bool = False,
) -> Dict[str, Any]:
    """Run the policy gate.

    Returns a dict with:
        - route: SENSITIVE_REVIEW | HUMAN_REVIEW | AUTO_ASSIGN | AUTO_ASSIGN_AND_FLAG
        - policy_decision: PolicyDecision fields as dict
        - sensitive: bool (one-way ratchet)
        - review_required: bool
        - allowed_actions: [str]
        - warnings: [str]
    """
    warnings: List[str] = []

    # Unknown category is rejected by deterministic code (never from model)
    if not category_id:
        return {
            "route": "HUMAN_REVIEW",
            "sensitive": sensitive,
            "review_required": True,
            "allowed_actions": [],
            "policy_decision": {},
            "warnings": ["No category_id — cannot apply policy. Routing to human review."],
        }

    # Compute effective policy from Category Master + local rules
    decision: PolicyDecision = effective(category_id, taluka, policy_version)

    # Sensitivity one-way ratchet — model can never downgrade sensitivity
    effective_sensitive = (
        decision.sensitive
        or keyword_sensitive
        or model_sensitive_signal
        or previously_sensitive
        or sensitive
    )
    # Identity hiding is also one-way
    effective_identity_hiding = decision.identity_hiding or identity_hiding

    # Confidence gate: low confidence routes to human review
    low_confidence = confidence is not None and confidence < CONFIDENCE_THRESHOLD

    # Determine route
    if effective_sensitive or effective_identity_hiding:
        route = "SENSITIVE_REVIEW"
        review_required = True
    elif low_confidence:
        route = "HUMAN_REVIEW"
        review_required = True
    elif not decision.auto_resolution_allowed:
        route = "HUMAN_REVIEW"
        review_required = True
    elif decision.review_required:
        route = "AUTO_ASSIGN_AND_FLAG"
        review_required = True
    else:
        route = "AUTO_ASSIGN"
        review_required = False

    # Build allowed actions from policy
    allowed_actions = list(decision.allowed_actions)
    if review_required:
        # Remove auto-resolution actions when review is required
        allowed_actions = [a for a in allowed_actions if a not in ("propose_resolution",)]

    if effective_sensitive:
        warnings.append("Sensitive grievance — auto-closure prohibited.")

    return {
        "route": route,
        "sensitive": effective_sensitive,
        "identity_hiding": effective_identity_hiding,
        "review_required": review_required,
        "allowed_actions": allowed_actions,
        "policy_decision": {
            "category_id": decision.category_id,
            "department_id": decision.department_id,
            "department_name": decision.department_name,
            "sla_days": decision.sla_days,
            "sensitive": decision.sensitive,
            "auto_resolution_allowed": decision.auto_resolution_allowed,
            "local_rule_applied": decision.local_rule_applied,
            "policy_version": decision.policy_version,
            "reasons": decision.reasons,
        },
        "warnings": warnings,
    }
