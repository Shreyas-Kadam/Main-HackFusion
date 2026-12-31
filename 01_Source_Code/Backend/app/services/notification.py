"""Notification domain service."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


async def create_notification(
    session: AsyncSession,
    *,
    recipient_profile_id: UUID,
    event_type: str,
    title: str,
    body: str,
    grievance_id: UUID | None = None,
    payload: dict | None = None,
) -> Notification:
    notification = Notification(
        recipient_profile_id=recipient_profile_id,
        grievance_id=grievance_id,
        event_type=event_type,
        title=title,
        body=body,
        payload=payload or {},
    )
    session.add(notification)
    await session.flush()
    return notification
