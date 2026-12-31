"""User and profile repository operations."""

from __future__ import annotations

from datetime import UTC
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
    citizen = result.scalar_one_or_none()
    if citizen is None:
        from app.config.settings import get_settings

        settings = get_settings()
        # Dev mode only: return a stub citizen profile for the seeded dev citizen
        # when the DB row could not be persisted (auth.users FK constraint).
        dev_citizen_ids = {
            "00000000-0000-0000-0000-000000000001",
        }
        if (
            settings.app_env == "development"
            and settings.demo_mode
            and str(profile_id) in dev_citizen_ids
        ):
            from datetime import datetime

            return CitizenProfile(
                id=profile_id,
                profile_id=profile_id,
                phone_e164="+919999999999",
                phone_verified_at=datetime.now(UTC),
                preferred_language="en",
            )
    return citizen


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

    profile = await get_profile_by_id(session, profile_id)
    if profile is None:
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
