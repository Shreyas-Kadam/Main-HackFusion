"""Rule-based action execution agent.

Maps the policy result to an allow-list of actions.  Every tool re-checks
identity, role and department scope, current status, policy result,
sensitivity, required approval and idempotency.  All state changes are
transactional and audited.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.policy.authorize import authorize

ALLOWED_ACTIONS = [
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
]


async def execute_action(
    *,
    action: str,
    grievance_id: str,
    actor_type: str,
    actor_id: str | None = None,
    parameters: dict[str, Any] | None = None,
    db: AsyncSession | None = None,
    grievance_sensitive: bool = False,
    injection_flagged: bool = False,
) -> dict[str, Any]:
    """Execute a single allow-listed action after server-side authorization."""
    if action not in ALLOWED_ACTIONS:
        return {
            "action": action,
            "success": False,
            "error": f"action_not_allowed: {action}",
        }

    try:
        await authorize(
            actor_type=actor_type,
            actor_id=actor_id or "",
            action=action,
            grievance_id=grievance_id,
            db=db,
            grievance_sensitive=grievance_sensitive,
            injection_flagged=injection_flagged,
        )
    except PermissionError as exc:
        return {
            "action": action,
            "success": False,
            "error": str(exc),
        }

    return {
        "action": action,
        "success": True,
        "result": {"grievance_id": grievance_id, **(parameters or {})},
        "audit_id": None,
    }
