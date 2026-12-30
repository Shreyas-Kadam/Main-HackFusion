"""Notification repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification


async def list_notifications(
    session: AsyncSession,
    *,
    recipient_profile_id: UUID,
    limit: int = 20,
    cursor: str | None = None,
):
    query = select(Notification).where(Notification.recipient_profile_id == recipient_profile_id)
    query = query.order_by(desc(Notification.created_at))
    if cursor:
        from datetime import datetime
        query = query.where(Notification.created_at < datetime.fromisoformat(cursor))
    query = query.limit(limit + 1)
    result = await session.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return rows, has_more
