"""User and profile repository operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import CitizenProfile, OfficerProfile, Profile


async def get_profile_by_id(session: AsyncSession, profile_id: UUID) -> Profile | None:
    result = await session.execute(select(Profile).where(Profile.id == profile_id))
    return result.scalar_one_or_none()


async def get_profile_by_email(session: AsyncSession, email: str) -> Profile | None:
    result = await session.execute(select(Profile).where(Profile.email == email))
    return result.scalar_one_or_none()


async def get_citizen_profile(session: AsyncSession, profile_id: UUID) -> CitizenProfile | None:
    result = await session.execute(
        select(CitizenProfile).where(CitizenProfile.profile_id == profile_id)
    )
    return result.scalar_one_or_none()


async def get_citizen_profile_by_phone(
    session: AsyncSession, phone_e164: str
) -> CitizenProfile | None:
    result = await session.execute(
        select(CitizenProfile).where(CitizenProfile.phone_e164 == phone_e164)
    )
    return result.scalar_one_or_none()


async def get_officer_profile(
    session: AsyncSession, profile_id: UUID
) -> OfficerProfile | None:
    result = await session.execute(
        select(OfficerProfile).where(OfficerProfile.profile_id == profile_id)
    )
    return result.scalar_one_or_none()


async def create_citizen_profile(
    session: AsyncSession,
    *,
    profile_id: UUID,
    email: str,
    phone_e164: str,
    phone_verified_at,
    preferred_language: str | None = None,
    display_name: str | None = None,
) -> CitizenProfile:
    from app.models.user import Profile

    profile = Profile(
        id=profile_id,
        email=email,
        display_name=display_name,
        role="citizen",
        email_verified_at=None,
    )
    session.add(profile)
    await session.flush()

    citizen = CitizenProfile(
        id=profile_id,
        profile_id=profile_id,
        phone_e164=phone_e164,
        phone_verified_at=phone_verified_at,
        preferred_language=preferred_language,
    )
    session.add(citizen)
    await session.flush()
    return citizen
