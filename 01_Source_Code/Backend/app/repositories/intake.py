"""Intake session repository: drafts, messages, confirmation."""

from __future__ import annotations

import uuid
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.intake import IntakeSession


async def create_intake_session(
    session: AsyncSession,
    *,
    citizen_id: UUID,
    language: str | None = None,
    raw_text: str | None = None,
    transcript_text: str | None = None,
    draft_payload: dict | None = None,
    messages: list[dict] | None = None,
) -> IntakeSession:
    intake = IntakeSession(
        id=uuid.uuid4(),
        citizen_id=citizen_id,
        status="DRAFT",
        language=language,
        raw_text=raw_text,
        transcript_text=transcript_text,
        draft_payload=draft_payload or {},
        messages=messages or [],
    )
    session.add(intake)
    await session.flush()
    return intake


async def get_intake_session(
    session: AsyncSession,
    intake_id: UUID,
) -> IntakeSession | None:
    result = await session.execute(
        select(IntakeSession).where(IntakeSession.id == intake_id)
    )
    return result.scalar_one_or_none()


async def update_intake_draft(
    session: AsyncSession,
    intake_id: UUID,
    *,
    draft_payload: dict,
    raw_text: str | None = None,
    transcript_text: str | None = None,
    language: str | None = None,
) -> IntakeSession | None:
    intake = await get_intake_session(session, intake_id)
    if intake is None:
        return None
    intake.draft_payload = draft_payload
    if raw_text is not None:
        intake.raw_text = raw_text
    if transcript_text is not None:
        intake.transcript_text = transcript_text
    if language is not None:
        intake.language = language
    session.add(intake)
    await session.flush()
    return intake


async def mark_intake_confirmed(
    session: AsyncSession,
    intake_id: UUID,
    grievance_id: UUID,
) -> IntakeSession | None:
    """Mark an intake session as confirmed and link to the grievance."""
    intake = await get_intake_session(session, intake_id)
    if intake is None:
        return None
    intake.status = "CONFIRMED"
    intake.grievance_id = grievance_id
    session.add(intake)
    await session.flush()
    return intake


async def list_intake_sessions_for_citizen(
    session: AsyncSession,
    citizen_id: UUID,
    *,
    limit: int = 20,
    cursor: str | None = None,
):
    query = select(IntakeSession).where(IntakeSession.citizen_id == citizen_id)
    query = query.order_by(desc(IntakeSession.created_at))
    if cursor:
        from datetime import datetime
        query = query.where(IntakeSession.created_at < datetime.fromisoformat(cursor))
    query = query.limit(limit + 1)
    result = await session.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return rows, has_more
