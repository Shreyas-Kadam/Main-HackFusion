"""Authentication and onboarding domain services."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Profile
from app.repositories.user import (
    create_citizen_profile,
    get_citizen_profile,
    get_citizen_profile_by_phone,
    get_profile_by_id,
)


async def ensure_profile_from_google(
    session: AsyncSession,
    *,
    supabase_user_id: UUID,
    email: str,
    display_name: str | None = None,
    email_verified: bool = False,
) -> Profile:
    """Get or create a citizen profile from verified Supabase Auth user claims."""
    now = datetime.now(UTC)
    profile = await get_profile_by_id(session, supabase_user_id)
    if profile is None:
        profile = Profile(
            id=supabase_user_id,
            email=email,
            display_name=display_name,
            role="citizen",
            email_verified_at=now if email_verified else None,
        )
        session.add(profile)
        await session.flush()
    elif email_verified and profile.email_verified_at is None:
        profile.email_verified_at = now
        session.add(profile)
        await session.flush()
    return profile


async def is_email_verified(session: AsyncSession, profile_id: UUID) -> bool:
    profile = await get_profile_by_id(session, profile_id)
    return profile is not None and profile.email_verified_at is not None


async def claim_phone_number(
    session: AsyncSession,
    *,
    profile_id: UUID,
    phone_e164: str,
) -> None:
    """Claim a unique verified phone number for a profile.

    Raises if the phone is already claimed by another profile or if the
    profile does not exist.
    """
    existing = await get_citizen_profile_by_phone(session, phone_e164)
    if existing is not None and existing.profile_id != profile_id:
        raise ValueError("phone_number_already_claimed")

    citizen = await get_citizen_profile(session, profile_id)
    now = datetime.now(UTC)

    if citizen is None:
        profile = await get_profile_by_id(session, profile_id)
        if profile is None:
            raise ValueError("profile_not_found")
        await create_citizen_profile(
            session,
            profile_id=profile_id,
            email=profile.email,
            phone_e164=phone_e164,
            phone_verified_at=now,
        )
    else:
        citizen.phone_e164 = phone_e164
        citizen.phone_verified_at = now
        session.add(citizen)
    await session.flush()
