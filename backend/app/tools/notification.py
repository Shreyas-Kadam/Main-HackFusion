"""Notification tools: send_in_app_notification."""

from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.policy.authorize import authorize
from app.tools.registry import register_tool


class SendNotificationInput(BaseModel):
    recipient_id: str
    title: str
    body: str
    grievance_id: str | None = None
    actor_id: str = "system"


async def send_notification_handler(
    inp: SendNotificationInput,
    *,
    actor_type: str = "system",
    db: AsyncSession | None = None,
) -> dict:
    await authorize(
        actor_type=actor_type,
        actor_id=inp.actor_id,
        action="send_in_app_notification",
        grievance_id=inp.grievance_id,
        db=db,
    )
    return {
        "action": "send_in_app_notification",
        "recipient_id": inp.recipient_id,
        "success": True,
    }


register_tool(
    name="send_in_app_notification",
    input_schema=SendNotificationInput,
    handler=send_notification_handler,
    guard="authenticated",
)
