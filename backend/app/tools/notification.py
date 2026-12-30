"""Notification tools: send_in_app_notification."""

from __future__ import annotations

from app.tools.registry import register_tool, ToolSpec
from pydantic import BaseModel


class SendNotificationInput(BaseModel):
    recipient_id: str
    title: str
    body: str
    grievance_id: str | None = None


async def send_notification_handler(inp: SendNotificationInput) -> dict:
    return {
        "action": "send_in_app_notification",
        "recipient_id": inp.recipient_id,
        "success": True,
        "message": "stub - implement with notification service",
    }


register_tool(
    name="send_in_app_notification",
    input_schema=SendNotificationInput,
    handler=send_notification_handler,
    guard="authenticated",
)
