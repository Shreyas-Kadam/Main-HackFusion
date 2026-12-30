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
from app.tools.registry import get_tool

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
    """Execute a single allow-listed action through the registered tool after authorization."""
    if action not in ALLOWED_ACTIONS:
        return {
            "action": action,
            "success": False,
            "error": f"action_not_allowed: {action}",
        }

    try:
        await authorize(
            actor_type=actor_type,
            actor_id=actor_id or ("ai_system" if actor_type.strip().lower() in {"system", "ai_system"} else ""),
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

    spec = get_tool(action)
    if spec is None:
        return {
            "action": action,
            "success": False,
            "error": f"action_not_implemented: {action}",
        }

    params = dict(parameters or {})
    params.setdefault("grievance_id", grievance_id)
    params.setdefault("actor_id", actor_id or "")

    try:
        validated = spec.input_schema(**params)
    except Exception as exc:  # noqa: BLE001
        return {
            "action": action,
            "success": False,
            "error": f"invalid_parameters: {exc}",
        }

    return await spec.handler(validated, actor_type=actor_type, db=db)
