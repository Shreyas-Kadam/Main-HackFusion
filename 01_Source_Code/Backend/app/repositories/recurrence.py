"""Recurrence repository."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recurrence import RecurrenceFinding


async def get_recurrence_finding(
    session: AsyncSession,
    taluka: str,
    locality: str,
) -> RecurrenceFinding | None:
    result = await session.execute(
        select(RecurrenceFinding).where(
            RecurrenceFinding.taluka == taluka,
            RecurrenceFinding.locality == locality,
        )
    )
    return result.scalar_one_or_none()
