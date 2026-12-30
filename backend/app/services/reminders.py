"""Reminder domain service (Extension 5 - silent citizens)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recurrence import Reminder


async def create_reminder(
    session: AsyncSession,
    *,
    reminder_type: str,
    channel: str = "in_app",
    grievance_id: UUID | None = None,
    intake_session_id: UUID | None = None,
) -> Reminder:
    reminder = Reminder(
        grievance_id=grievance_id,
        intake_session_id=intake_session_id,
        reminder_type=reminder_type,
        channel=channel,
    )
    session.add(reminder)
    await session.flush()
    return reminder
