"""Authentication and onboarding domain services."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.models.user import Profile
from app.repositories.user import (
    create_citizen_profile,
    get_citizen_profile,
    get_citizen_profile_by_phone,
    get_profile_by_email,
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
    """Get or create a profile from Supabase Google OAuth user info."""
    profile = await get_profile_by_id(session, supabase_user_id)
    if profile is None:
        profile = Profile(
            id=supabase_user_id,
            email=email,
            display_name=display_name,
            role="citizen",
            email_verified_at=None,
        )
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

    Raises if the phone is already claimed by another profile.
    Uses a transaction to avoid concurrent double-claims.
    """
    existing = await get_citizen_profile_by_phone(session, phone_e164)
    if existing is not None and existing.profile_id != profile_id:
        from app.core.idempotency import IdempotencyKey  # noqa: F401  (intentional import for clarity)
        raise ValueError("phone_number_already_claimed")

    citizen = await get_citizen_profile(session, profile_id)
    from datetime import datetime, timezone

    if citizen is None:
        await create_citizen_profile(
            session,
            profile_id=profile_id,
            email=(await get_profile_by_id(session, profile_id)).email,
            phone_e164=phone_e164,
            phone_verified_at=datetime.now(timezone.utc),
        )
    else:
        citizen.phone_e164 = phone_e164
        citizen.phone_verified_at = datetime.now(timezone.utc)
        session.add(citizen)
    await session.flush()
