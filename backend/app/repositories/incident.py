"""Incident repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.incident import Incident


async def get_incident(
    session: AsyncSession,
    incident_id: UUID,
) -> Incident | None:
    result = await session.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    return result.scalar_one_or_none()


async def create_incident(
    session: AsyncSession,
    *,
    title: str | None = None,
    category_id: str | None = None,
    taluka: str | None = None,
    locality: str | None = None,
) -> Incident:
    incident = Incident(
        title=title,
        category_id=category_id,
        taluka=taluka,
        locality=locality,
    )
    session.add(incident)
    await session.flush()
    return incident
