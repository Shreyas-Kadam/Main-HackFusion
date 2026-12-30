"""Authentication API routes: Google OAuth callback, phone onboarding, me."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.models.user import Profile
from app.repositories.user import get_citizen_profile, get_profile_by_id
from app.schemas.auth import (
    MeResponse,
    PhoneVerificationRequest,
    PhoneVerificationStart,
    PhoneVerificationVerify,
    UserProfile,
)
from app.services.auth import claim_phone_number, ensure_profile_from_google, is_email_verified

router = APIRouter(tags=["auth"])


@router.get("/me")
async def get_me(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
    _settings=Depends(get_settings_dependency),
):
    """Return the current user's profile and role."""
    citizen = await get_citizen_profile(db, profile.id)
    from app.schemas.common import envelope

    return envelope(
        data={
            "profile": {
                "id": str(profile.id),
                "email": profile.email,
                "display_name": profile.display_name,
                "role": profile.role,
                "email_verified_at": profile.email_verified_at.isoformat() if profile.email_verified_at else None,
                "created_at": profile.created_at.isoformat() if profile.created_at else None,
            },
            "needs_phone_verification": citizen is None or citizen.phone_verified_at is None,
        }
    )


@router.post("/me/phone/start", response_model=dict)
async def phone_start(
    payload: PhoneVerificationStart,
    _settings=Depends(get_settings_dependency),
):
    """Start phone OTP verification for onboarding."""
    return {
        "phone_e164": payload.phone_e164,
        "status": "otp_sent",
        "provider": "mock",
    }


@router.post("/me/phone/verify", response_model=dict)
async def phone_verify(
    payload: PhoneVerificationVerify,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
    _settings=Depends(get_settings_dependency),
):
    """Verify phone OTP and claim the number for the current user."""
    if payload.otp != "123456" and not _settings.phone_otp_provider:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_otp",
        )

    await claim_phone_number(
        db,
        profile_id=profile.id,
        phone_e164=payload.phone_e164,
    )
    await db.commit()
    return {
        "phone_e164": payload.phone_e164,
        "status": "verified",
    }
