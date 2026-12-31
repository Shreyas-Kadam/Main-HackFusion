"""Authentication API routes: Google OAuth callback, phone onboarding, me."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.config.settings import Settings
from app.models.user import Profile
from app.repositories.user import get_citizen_profile
from app.schemas.auth import (
    PhoneVerificationStart,
    PhoneVerificationVerify,
)
from app.services.auth import (
    claim_phone_number,
)

router = APIRouter(tags=["auth"])


@router.get("/me")
async def get_me(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    _settings: Annotated[Settings, Depends(get_settings_dependency)],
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
            "needs_phone_verification": (
                profile.role == "citizen"
                and (citizen is None or citizen.phone_verified_at is None)
            ),
        }
    )


def _ensure_mock_otp_allowed(settings: Settings) -> None:
    """Allow mock OTP only in development+demo mode; fail closed otherwise."""
    if settings.phone_otp_provider:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="phone_otp_provider_not_implemented",
        )
    if not (settings.app_env == "development" and settings.demo_mode):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="phone_otp_not_configured",
        )


@router.post("/me/phone/start", response_model=dict)
async def phone_start(
    payload: PhoneVerificationStart,
    profile: Annotated[Profile, Depends(get_current_profile)],
    settings: Annotated[Settings, Depends(get_settings_dependency)],
):
    """Start phone OTP verification for onboarding (authenticated users only)."""
    _ = profile
    _ensure_mock_otp_allowed(settings)
    return {
        "phone_e164": payload.phone_e164,
        "status": "otp_sent",
        "provider": "mock",
    }


@router.post("/me/phone/verify", response_model=dict)
async def phone_verify(
    payload: PhoneVerificationVerify,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings_dependency)],
):
    """Verify phone OTP and claim the number for the current user."""
    _ensure_mock_otp_allowed(settings)
    if payload.otp != "123456":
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
