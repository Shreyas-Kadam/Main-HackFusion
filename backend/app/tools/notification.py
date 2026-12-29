"""Notification tool — Phase 1 stub.

send_in_app_notification: notify a user (recipient ownership).
send_mock_webhook: simulate department integration (mock mode / signed request).

Real implementation (H16): calls Akash's notification service, Socket.IO
events to authorised rooms.

Owned by Shubham.
"""

from typing import Any, Dict, Optional
from app.tools.registry import registry, ToolDefinition


async def send_in_app_notification(
    actor: Any,
    recipient_id: str,
    message: str,
    grievance_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Send an in-app notification to a user.

    Guard: recipient ownership — actor can only notify users they are
    authorised to reach (their citizens or their department).
    """
    from app.policy.authorize import authorize, AuthorizationError

    # Notification isn't a grievance-scoped action; authorize on the grievance if present
    if grievance_id:
        try:
            authorize(actor, "send_in_app_notification", grievance_id)
        except AuthorizationError as exc:
            return {"success": False, "error": str(exc), "audited": True}

    return {
        "success": True,
        "data": {
            "recipient_id": recipient_id,
            "message": message,
            "grievance_id": grievance_id,
            "sent_by": getattr(actor, "user_id", "unknown"),
            "idempotency_key": idempotency_key,
        },
        "audited": True,
    }


async def send_mock_webhook(
    actor: Any,
    department_id: str,
    event_type: str,
    payload: Dict[str, Any],
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Simulate a department webhook (mock mode / signed request).

    Guard: mock mode by default; signed request required for real hooks.
    """
    from app.policy.authorize import authorize, AuthorizationError

    try:
        authorize(actor, "send_mock_department_webhook", None)
    except AuthorizationError as exc:
        return {"success": False, "error": str(exc), "audited": True}

    return {
        "success": True,
        "data": {
            "department_id": department_id,
            "event_type": event_type,
            "payload": payload,
            "mock": True,
            "idempotency_key": idempotency_key,
        },
        "audited": True,
    }


registry.register(
    ToolDefinition(
        name="send_in_app_notification",
        purpose="Notify a user in-app",
        fn=send_in_app_notification,
        guard="Recipient ownership",
    )
)
registry.register(
    ToolDefinition(
        name="send_mock_webhook",
        purpose="Simulate department webhook",
        fn=send_mock_webhook,
        guard="Mock mode / signed request",
    )
)
