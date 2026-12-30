"""Reminder domain service (Extension 5 - silent citizens)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import async_now
from app.models.recurrence import Reminder


async def create_reminder(
    session: AsyncSession,
    *,
    reminder_type: str,
    channel: str = "in_app",
    grievance_id: UUID | None = None,
    intake_session_id: UUID | None = None,
    sent_at: datetime | None = None,
    idempotency_key: str | None = None,
) -> Reminder:
    reminder = Reminder(
        grievance_id=grievance_id,
        intake_session_id=intake_session_id,
        reminder_type=reminder_type,
        channel=channel,
        sent_at=sent_at or await async_now(),
        idempotency_key=idempotency_key,
    )
    session.add(reminder)
    await session.flush()
    return reminder
