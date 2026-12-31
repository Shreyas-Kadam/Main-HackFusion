"""Shared seed helpers for tests that need real parent rows (PostgreSQL FKs)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from app.models.user import CitizenProfile, Profile


async def seed_citizen(session, citizen_id: UUID) -> None:
    """Persist the citizen's Profile and CitizenProfile if they are missing."""
    found = await session.execute(
        select(CitizenProfile).where(CitizenProfile.profile_id == citizen_id)
    )
    if found.scalar_one_or_none() is not None:
        return

    now = datetime.now(UTC)
    session.add(
        Profile(id=citizen_id, email="citizen@demo.in", role="citizen", email_verified_at=now)
    )
    await session.flush()
    session.add(
        CitizenProfile(
            id=citizen_id,
            profile_id=citizen_id,
            phone_e164="+919999999999",
            phone_verified_at=now,
        )
    )
    await session.commit()
