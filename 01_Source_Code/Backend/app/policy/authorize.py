"""Real server-side authorization: deny by default, never trust LLM or citizen claims."""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import Grievance
from app.models.user import OfficerProfile, Profile

logger = logging.getLogger(__name__)

_SYSTEM_ALLOWED_ACTIONS = frozenset(
    {
        "acknowledge_grievance",
        "create_human_review",
        "send_in_app_notification",
        "send_mock_department_webhook",
        "request_citizen_information",
    }
)
_ADMIN_ONLY_ACTIONS = frozenset(
    {
        "activate_policy",
        "validate_policy",
        "manage_officers",
        "change_system_policy",
    }
)
_OFFICER_ACTIONS = frozenset(
    {
        "acknowledge_grievance",
        "assign_department",
        "assign_officer",
        "create_work_order",
        "escalate_grievance",
        "update_grievance_status",
        "propose_resolution",
        "decide_sensitive_review",
        "send_in_app_notification",
    }
)
_CITIZEN_SELF_ACTIONS = frozenset(
    {
        "submit_grievance",
        "confirm_intake",
        "request_citizen_information",
    }
)


def _deny(actor_type: str, actor_id: str, action: str, reason: str) -> None:
    logger.warning(
        "Authorization denied actor_type=%s actor_id=%s action=%s reason=%s",
        actor_type,
        actor_id[:12] if actor_id else "none",
        action,
        reason,
    )
    raise PermissionError(f"authorization_denied: {reason}")


async def authorize(
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    grievance_id: str | None = None,
    db: AsyncSession | None = None,
    grievance: Grievance | None = None,
    grievance_sensitive: bool = False,
    injection_flagged: bool = False,
) -> None:
    """Enforce server-side authorization from trusted DB records. Deny by default.

    Human actors (`citizen`, `officer`, `admin`) always require a live `db`
    session to verify `Profile`, `OfficerProfile`, and `Grievance` ownership.
    `system` / `ai_system` is restricted to non-privileged automated actions
    and cannot act on sensitive or injection-flagged grievances (except
    creating a human review or sending a notification).
    """
    if not actor_type or not actor_id or not action:
        _deny(actor_type, actor_id, action, "missing_actor_or_action")

    normalized_type = actor_type.strip().lower()

    # Internal AI/system actor: strictly limited to non-privileged automated actions
    if normalized_type in {"system", "ai_system"}:
        if action not in _SYSTEM_ALLOWED_ACTIONS:
            _deny(actor_type, actor_id, action, "system_cannot_perform_privileged_action")
        is_restricted = bool(
            grievance_sensitive
            or injection_flagged
            or (grievance is not None and grievance.sensitive)
        )
        if is_restricted and action not in {"create_human_review", "send_in_app_notification"}:
            _deny(actor_type, actor_id, action, "system_cannot_act_on_restricted_grievance")
        return

    # Human actors MUST be verified against trusted database records
    if db is None:
        _deny(actor_type, actor_id, action, "database_session_required_for_authorization")

    try:
        actor_uuid = UUID(str(actor_id))
    except ValueError:
        _deny(actor_type, actor_id, action, "invalid_actor_uuid")

    profile = (
        await db.execute(select(Profile).where(Profile.id == actor_uuid))
    ).scalar_one_or_none()
    if profile is None:
        _deny(actor_type, actor_id, action, "actor_profile_not_found")

    resolved_role = profile.role
    resolved_dept: str | None = None
    resolved_level: str | None = None
    resolved_sensitive_perm = False

    if resolved_role == "officer":
        officer = (
            await db.execute(
                select(OfficerProfile).where(OfficerProfile.profile_id == actor_uuid)
            )
        ).scalar_one_or_none()
        if officer is None:
            _deny(actor_type, actor_id, action, "officer_profile_not_found")
        resolved_dept = str(officer.department_id)
        resolved_level = officer.officer_level
        resolved_sensitive_perm = bool(officer.can_review_sensitive)

    if grievance is None and grievance_id is not None:
        try:
            g_uuid = UUID(str(grievance_id))
        except ValueError:
            _deny(actor_type, actor_id, action, "invalid_grievance_uuid")
        grievance = (
            await db.execute(select(Grievance).where(Grievance.id == g_uuid))
        ).scalar_one_or_none()

    grievance_citizen_id = str(grievance.citizen_id) if grievance is not None else None
    grievance_department_id = (
        str(grievance.current_department_id)
        if grievance is not None and grievance.current_department_id
        else None
    )
    is_sensitive = bool(
        grievance_sensitive
        or injection_flagged
        or (grievance is not None and grievance.sensitive)
    )

    # Never allow actor_type claim to elevate above trusted DB role
    if normalized_type == "admin" and resolved_role != "admin":
        _deny(actor_type, actor_id, action, "admin_role_required")
    if normalized_type == "officer" and resolved_role not in {"officer", "admin"}:
        _deny(actor_type, actor_id, action, "officer_role_required")

    if resolved_role == "admin":
        return

    if action in _ADMIN_ONLY_ACTIONS:
        _deny(actor_type, actor_id, action, "admin_only_action")

    if resolved_role == "citizen":
        if action not in _CITIZEN_SELF_ACTIONS:
            _deny(actor_type, actor_id, action, "citizen_action_not_permitted")
        if grievance_id is not None and grievance_citizen_id != str(actor_id):
            _deny(actor_type, actor_id, action, "cross_citizen_access_denied")
        return

    if resolved_role == "officer":
        if action not in _OFFICER_ACTIONS:
            _deny(actor_type, actor_id, action, "officer_action_not_permitted")
        if grievance_department_id is not None and resolved_dept != grievance_department_id:
            _deny(actor_type, actor_id, action, "outside_officer_department_scope")
        if (
            is_sensitive
            and action
            in {
                "decide_sensitive_review",
                "update_grievance_status",
                "propose_resolution",
                "escalate_grievance",
            }
            and not resolved_sensitive_perm
            and resolved_level not in {"supervisor", "senior"}
        ):
            _deny(actor_type, actor_id, action, "sensitive_review_permission_required")
        return

    _deny(actor_type, actor_id, action, "unknown_role")
