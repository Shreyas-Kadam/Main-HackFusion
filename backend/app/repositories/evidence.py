"""Evidence repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import RepairEvidence


async def get_repair_evidence(
    session: AsyncSession,
    grievance_id: UUID,
) -> RepairEvidence | None:
    result = await session.execute(
        select(RepairEvidence).where(RepairEvidence.grievance_id == grievance_id)
    )
    return result.scalar_one_or_none()


async def create_repair_evidence(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    photo_before_url: str | None = None,
    photo_after_url: str | None = None,
    fingerprint_before: str | None = None,
    fingerprint_after: str | None = None,
    location_before: dict | None = None,
    location_after: dict | None = None,
    time_before=None,
    time_after=None,
    verdict: str = "NEEDS_MORE_EVIDENCE",
) -> RepairEvidence:
    evidence = RepairEvidence(
        grievance_id=grievance_id,
        photo_before_url=photo_before_url,
        photo_after_url=photo_after_url,
        fingerprint_before=fingerprint_before,
        fingerprint_after=fingerprint_after,
        location_before=location_before or {},
        location_after=location_after or {},
        time_before=time_before,
        time_after=time_after,
        verdict=verdict,
    )
    session.add(evidence)
    await session.flush()
    return evidence
