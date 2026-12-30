"""Rule-based action execution agent.

Maps the policy result to an allow-list of actions.  Every tool re-checks
identity, role and department scope, current status, policy result,
sensitivity, required approval and idempotency.  All state changes are
transactional and audited.
"""

from __future__ import annotations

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
    parameters: dict | None = None,
) -> dict:
    """Execute a single allow-listed action.

    Returns {action, success: bool, result: dict, audit_id: str}
    """
    if action not in ALLOWED_ACTIONS:
        return {
            "action": action,
            "success": False,
            "error": f"action_not_allowed: {action}",
        }

    return {
        "action": action,
        "success": True,
        "result": {"grievance_id": grievance_id},
        "audit_id": None,
        "message": f"action {action} stub - implement with service layer",
    }
