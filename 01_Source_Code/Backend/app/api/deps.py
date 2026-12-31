"""API dependencies: auth, DB session, settings."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient, PyJWTError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.database.session import get_session_factory
from app.models.user import Profile
from app.repositories.user import get_profile_by_id

logger = logging.getLogger(__name__)

# Dev auth: fixed tokens mapped to stable dev profiles.
# Only active when APP_ENV=development and DEMO_MODE=true.
DEV_TOKENS: dict[str, dict] = {
    "mock-dev-token": {
        "profile_id": UUID("00000000-0000-0000-0000-000000000001"),
        "email": "citizen@demo.in",
        "role": "citizen",
        "display_name": "Demo Citizen",
    },
    "mock-officer-token": {
        "profile_id": UUID("00000000-0000-0000-0000-000000000002"),
        "email": "officer@demo.in",
        "role": "officer",
        "display_name": "Demo Duty Officer",
    },
    "mock-senior-token": {
        "profile_id": UUID("00000000-0000-0000-0000-000000000003"),
        "email": "senior@demo.in",
        "role": "officer",
        "display_name": "Demo Senior Officer",
    },
    "mock-admin-token": {
        "profile_id": UUID("00000000-0000-0000-0000-000000000004"),
        "email": "admin@demo.in",
        "role": "admin",
        "display_name": "Demo Admin",
    },
}


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a DB session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        from sqlalchemy import text

        await session.execute(text("SELECT 1"))
        yield session


def get_settings_dependency():
    """Return the cached application settings instance."""
    return get_settings()


def _bearer_token(authorization: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        return authorization.split(" ", 1)[1]
    return None


async def _ensure_supabase_auth_user(email: str) -> UUID | None:
    """Ensure a Supabase auth user exists for the given email; return their UUID."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        return None

    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
        "Content-Type": "application/json",
    }

    fixed_id = {
        "citizen@demo.in": "00000000-0000-0000-0000-000000000001",
        "officer@demo.in": "00000000-0000-0000-0000-000000000002",
        "senior@demo.in": "00000000-0000-0000-0000-000000000003",
        "admin@demo.in": "00000000-0000-0000-0000-000000000004",
    }.get(email)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Try to find existing user by email
            try:
                resp = await client.get(
                    f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users",
                    headers=headers,
                    params={"filter": f"email.eq.{email}"},
                )
                if resp.status_code == 200:
                    users = resp.json().get("users", [])
                    if users:
                        return UUID(users[0]["id"])
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                logger.debug("Supabase admin user lookup skipped: %s", exc)

            # Create new user
            body = {
                "email": email,
                "email_confirm": True,
                "user_metadata": {"role": "citizen"},
            }
            if fixed_id:
                body["id"] = fixed_id

            resp = await client.post(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users",
                headers=headers,
                json=body,
            )
            if resp.status_code in (200, 201):
                return UUID(resp.json().get("id") or fixed_id)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.debug("Supabase admin user ensure skipped: %s", exc)
    return UUID(fixed_id) if fixed_id else None


async def _ensure_dev_profile(
    db: AsyncSession, dev_info: dict
) -> Profile:
    """Create a dev profile (and citizen/officer profile) if missing."""
    from datetime import datetime

    from app.models.user import CitizenProfile, OfficerProfile

    profile_id = dev_info["profile_id"]
    email = dev_info["email"]
    now = datetime.now(UTC)

    existing = await get_profile_by_id(db, profile_id)
    if existing is not None:
        return existing

    # Ensure Supabase auth user exists (best effort)
    await _ensure_supabase_auth_user(email)

    profile = Profile(
        id=profile_id,
        email=email,
        display_name=dev_info["display_name"],
        role=dev_info["role"],
        email_verified_at=now,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(profile)
        await db.flush()

        if dev_info["role"] == "citizen":
            citizen = CitizenProfile(
                id=profile_id,
                profile_id=profile_id,
                phone_e164="+919999999999",
                phone_verified_at=now,
                preferred_language="en",
            )
            db.add(citizen)
        elif dev_info["role"] == "officer":
            from app.models.user import Department

            result = await db.execute(
                __import__("sqlalchemy").select(Department).limit(1)
            )
            dept = result.scalar_one_or_none()
            is_senior = email == "senior@demo.in"
            officer = OfficerProfile(
                id=profile_id,
                profile_id=profile_id,
                department_id=dept.id if dept else None,
                can_review_sensitive=is_senior,
                is_department_head=is_senior,
                officer_level="senior" if is_senior else "duty",
            )
            db.add(officer)

        await db.flush()
    except (SQLAlchemyError, RuntimeError):
        await db.rollback()
    return profile


@lru_cache(maxsize=4)
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def decode_supabase_jwt(token: str) -> dict:
    """Verify and decode a Supabase JWT using the configured JWKS URL."""
    settings = get_settings()
    jwk_client = _get_jwk_client(settings.supabase_jwks_url)
    signing_key = jwk_client.get_signing_key_from_jwt(token)
    decode_kwargs: dict = {
        "algorithms": ["RS256", "ES256"],
        "audience": "authenticated",
    }
    if settings.supabase_url:
        decode_kwargs["issuer"] = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    return jwt.decode(token, signing_key.key, **decode_kwargs)


def _is_trusted_email_verified(payload: dict) -> bool:
    """Return True only when server-controlled JWT claims confirm the email.

    Never trust `user_metadata` (`raw_user_meta_data`) because users can edit it.
    """
    app_meta = payload.get("app_metadata")
    app_verified = app_meta.get("email_verified") if isinstance(app_meta, dict) else None
    return bool(
        payload.get("email_confirmed_at")
        or payload.get("email_verified") is True
        or app_verified is True
    )


async def get_current_profile(
    db: Annotated[AsyncSession, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
) -> Profile:
    """Resolve the current profile from a Supabase access token.

    In dev mode (APP_ENV=development, DEMO_MODE=true), accepts fixed dev
    tokens mapped to stable seeded profiles.  In production, verifies the
    Supabase JWT signature against the JWKS URL.
    """
    settings = get_settings()

    token = _bearer_token(authorization)

    # Dev mode: fixed tokens mapped to stable profiles
    if (
        settings.app_env == "development"
        and settings.demo_mode
        and token
        and token in DEV_TOKENS
    ):
        dev_info = DEV_TOKENS[token]
        profile = await get_profile_by_id(db, dev_info["profile_id"])
        if profile is None:
            profile = await _ensure_dev_profile(db, dev_info)
            try:
                await db.commit()
            except (SQLAlchemyError, RuntimeError):
                await db.rollback()
        return profile

    # Production: verify Supabase JWT
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing_or_invalid_authorization",
        )

    if not settings.supabase_jwks_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="auth_not_configured",
        )

    try:
        payload = decode_supabase_jwt(token)
        if payload.get("is_anonymous") is True:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="anonymous_users_not_allowed",
            )
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="invalid_token",
            )
    except PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_token",
        )

    try:
        profile_uuid = UUID(user_id)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_token",
        )

    email_verified = _is_trusted_email_verified(payload)
    profile = await get_profile_by_id(db, profile_uuid)
    if not profile:
        from app.services.auth import ensure_profile_from_google

        email = payload.get("email") or ""
        if not email:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="profile_not_found",
            )
        user_meta = payload.get("user_metadata")
        user_meta = user_meta if isinstance(user_meta, dict) else {}
        display_name = (
            user_meta.get("full_name") or user_meta.get("name") or email.split("@")[0]
        )
        profile = await ensure_profile_from_google(
            db,
            supabase_user_id=profile_uuid,
            email=email,
            display_name=display_name,
            email_verified=email_verified,
        )
        await db.commit()
    elif email_verified and profile.email_verified_at is None:
        profile.email_verified_at = datetime.now(UTC)
        db.add(profile)
        await db.commit()
    return profile


def require_role(allowed_roles: list[str]):
    """Dependency factory: require one of the given roles (non-async)."""

    async def checker(
        profile: Annotated[Profile, Depends(get_current_profile)],
    ) -> Profile:
        if profile.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="insufficient_role",
            )
        return profile

    return checker
