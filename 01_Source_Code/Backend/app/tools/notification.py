"""Notification tools: send_in_app_notification."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.models.grievance import Grievance
from app.models.user import Profile
from app.policy.authorize import authorize
from app.repositories.grievance import get_grievance_by_id
from app.repositories.user import get_citizen_profile, get_officer_profile
from app.services.audit import write_audit
from app.services.notification import create_notification
from app.tools.registry import register_tool


class SendNotificationInput(BaseModel):
    recipient_id: str
    title: str
    body: str
    grievance_id: str | None = None
    event_type: str = "SYSTEM_NOTIFICATION"
    actor_id: str = "system"


async def _authorize_recipient(
    session: AsyncSession,
    *,
    recipient_uuid: UUID,
    grievance: Grievance | None,
) -> Profile:
    """Verify recipient exists and is authorized for the given grievance context."""
    recipient = (
        await session.execute(select(Profile).where(Profile.id == recipient_uuid))
    ).scalar_one_or_none()
    if recipient is None:
        raise PermissionError("authorization_denied: recipient_profile_not_found")

    if grievance is None or recipient.role == "admin":
        return recipient

    if recipient.role == "citizen":
        citizen = await get_citizen_profile(session, recipient.id)
        if citizen is None or grievance.citizen_id != citizen.id:
            raise PermissionError("authorization_denied: unauthorized_notification_recipient")
        return recipient

    if recipient.role == "officer":
        officer = await get_officer_profile(session, recipient.id)
        if officer is None or officer.department_id is None:
            raise PermissionError("authorization_denied: unauthorized_notification_recipient")
        if grievance.current_department_id != officer.department_id:
            raise PermissionError("authorization_denied: unauthorized_notification_recipient")
        if (
            grievance.sensitive
            and not officer.can_review_sensitive
            and officer.officer_level not in {"supervisor", "senior"}
        ):
            raise PermissionError("authorization_denied: sensitive_recipient_permission_required")
        return recipient

    raise PermissionError("authorization_denied: unauthorized_notification_recipient")


async def _run_send_notification(
    session: AsyncSession,
    inp: SendNotificationInput,
    *,
    actor_type: str,
    commit: bool,
) -> dict:
    try:
        recipient_uuid = UUID(inp.recipient_id)
        grievance_uuid = UUID(inp.grievance_id) if inp.grievance_id else None
    except (ValueError, TypeError):
        return {
            "action": "send_in_app_notification",
            "recipient_id": inp.recipient_id,
            "success": False,
            "error": "invalid_uuid",
        }

    normalized_actor_type = (actor_type or "").strip().lower()
    grievance: Grievance | None = None
    if grievance_uuid is not None:
        grievance = await get_grievance_by_id(session, grievance_uuid)
        if grievance is None:
            return {
                "action": "send_in_app_notification",
                "recipient_id": str(recipient_uuid),
                "grievance_id": str(grievance_uuid),
                "success": False,
                "error": "grievance_not_found",
            }

    await authorize(
        actor_type=actor_type,
        actor_id=inp.actor_id,
        action="send_in_app_notification",
        grievance_id=inp.grievance_id,
        grievance=grievance,
        db=session,
    )

    if normalized_actor_type == "officer":
        if grievance is None:
            raise PermissionError("authorization_denied: grievance_required_for_officer_notification")
        if grievance.sensitive:
            actor_officer = await get_officer_profile(session, UUID(str(inp.actor_id)))
            if (
                actor_officer is None
                or (
                    not actor_officer.can_review_sensitive
                    and actor_officer.officer_level not in {"supervisor", "senior"}
                )
            ):
                raise PermissionError("authorization_denied: sensitive_review_permission_required")

    await _authorize_recipient(
        session,
        recipient_uuid=recipient_uuid,
        grievance=grievance,
    )

    notification = await create_notification(
        session,
        recipient_profile_id=recipient_uuid,
        grievance_id=grievance_uuid,
        event_type=inp.event_type,
        title=inp.title,
        body=inp.body,
        payload={"source": "tool"},
    )
    audit = await write_audit(
        session,
        actor_type="AI_SYSTEM" if normalized_actor_type in {"system", "ai_system"} else actor_type,
        actor_id=inp.actor_id if inp.actor_id != "system" else None,
        action="send_in_app_notification",
        entity_type="notification",
        entity_id=str(notification.id),
        reason=inp.title,
    )
    if commit:
        await session.commit()
    return {
        "action": "send_in_app_notification",
        "notification_id": str(notification.id),
        "recipient_id": str(recipient_uuid),
        "grievance_id": str(grievance_uuid) if grievance_uuid else None,
        "audit_id": str(audit.id) if audit else None,
        "success": True,
    }


async def send_notification_handler(
    inp: SendNotificationInput,
    *,
    actor_type: str = "system",
    db: AsyncSession | None = None,
) -> dict:
    """Persist an in-app notification after server-side actor and recipient authorization."""
    if db is not None:
        return await _run_send_notification(db, inp, actor_type=actor_type, commit=False)
    factory = get_session_factory()
    async with factory() as session:
        return await _run_send_notification(session, inp, actor_type=actor_type, commit=True)


register_tool(
    name="send_in_app_notification",
    input_schema=SendNotificationInput,
    handler=send_notification_handler,
    guard="authenticated",
)
