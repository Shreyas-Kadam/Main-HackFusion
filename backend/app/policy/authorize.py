"""Authorization — Phase 0 stub.

`authorize(actor, action, grievance_id)` is the single permission check
that every state change goes through. It looks at the signed-in user and
the active policy, never at complaint text.

Real implementation (H9): loads actor's profile/role/department from the
database, checks the action against the allow-list and department scope,
raises on refusal.

Owned by Shubham.
"""

from dataclasses import dataclass
from typing import Optional, Set


@dataclass
class Actor:
    """Authenticated actor making a request."""

    user_id: str
    role: str  # citizen | officer | admin
    department_id: Optional[str] = None
    officer_level: Optional[str] = None  # duty | supervisor | senior
    can_review_sensitive: bool = False
    is_department_head: bool = False


class AuthorizationError(Exception):
    """Raised when an actor is not authorised for an action."""

    def __init__(self, message: str, action: str, actor: Actor) -> None:
        super().__init__(message)
        self.action = action
        self.actor = actor


# Actions that every authorised actor can attempt (further checks apply per action)
ALLOWED_ACTIONS: Set[str] = {
    "acknowledge_grievance",
    "assign_department",
    "assign_officer",
    "create_work_order",
    "send_in_app_notification",
    "send_mock_department_webhook",
    "create_human_review",
    "escalate_grievance",
    "update_grievance_status",
    "request_citizen_information",
    "propose_resolution",
    "link_grievance",
    "unlink_grievance",
}

# Actions restricted to officers/admins
STAFF_ONLY_ACTIONS: Set[str] = {
    "assign_department",
    "assign_officer",
    "create_work_order",
    "create_human_review",
    "escalate_grievance",
    "update_grievance_status",
    "link_grievance",
    "unlink_grievance",
}

# Actions that can never be performed on sensitive grievances by AI
AI_RESTRICTED_ON_SENSITIVE: Set[str] = {
    "update_grievance_status",
    "propose_resolution",
}


def authorize(
    actor: Actor,
    action: str,
    grievance_id: Optional[str] = None,
) -> None:
    """Check that actor is authorised to perform action on grievance.

    Phase 0 stub: role-only check with the same signature as the real
    implementation. Raises AuthorizationError if refused.

    Real implementation (H9): full RBAC + department scope + sensitivity
    checks + policy result validation.
    """
    if action not in ALLOWED_ACTIONS:
        raise AuthorizationError(
            f"Unknown or disallowed action: {action}",
            action,
            actor,
        )

    if action in STAFF_ONLY_ACTIONS and actor.role not in ("officer", "admin"):
        raise AuthorizationError(
            f"Action '{action}' requires officer or admin role.",
            action,
            actor,
        )

    # Stub: citizens can only act on their own grievances (not enforced here yet)
    # Real: load grievance, check citizen_id, department scope, sensitivity.

    return None


def can_review_sensitive(actor: Actor) -> bool:
    """Whether an actor is authorised to review sensitive grievances."""
    return actor.can_review_sensitive or actor.role == "admin"
