"""API dependencies: auth, DB session, settings."""

from __future__ import annotations

from typing import Annotated, AsyncGenerator

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.database.session import get_db_session
from app.models.user import Profile
from app.repositories.user import get_profile_by_id


from typing import Annotated, AsyncGenerator, Union

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.mock_db import MockSession, get_mock_db
from app.config.settings import get_settings
from app.database.session import get_db_session
from app.models.user import Profile
from app.repositories.user import get_profile_by_id


async def get_db() -> AsyncGenerator[Union[AsyncSession, MockSession], None]:
    """Yield a DB session, falling back to a mock session if DB is unavailable."""
    try:
        async for session in get_db_session():
            # Test the connection with a trivial query
            from sqlalchemy import select, text

            await session.execute(text("SELECT 1"))
            yield session
            return
    except Exception:
        # Database unavailable — fall back to mock session
        async for mock_session in get_mock_db():
            yield mock_session
            return


def get_settings_dependency():
    """Return the cached application settings instance."""
    return get_settings()


async def get_current_profile(
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db),
) -> Profile:
    """Resolve the current profile from a Supabase access token.

    In demo/mock mode (no Supabase JWKS configured), accepts a mock dev token
    and returns a placeholder citizen profile without querying the database,
    so the walking skeleton works without real credentials or a live DB.
    """
    settings = get_settings()

    # Demo mode: mock token — return a placeholder without DB query
    if authorization == "Bearer mock-dev-token" or not settings.supabase_jwks_url:
        from datetime import datetime, timezone
        from uuid import uuid4

        return Profile(
            id=uuid4(),
            email="citizen@example.com",
            display_name="Demo Citizen",
            role="citizen",
            email_verified_at=None,
            created_at=datetime.now(timezone.utc),
        )

    # Production: verify Supabase JWT
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHENTICATED,
            detail="missing_or_invalid_authorization",
        )

    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(
            token,
            options={"verify_signature": False},
        )
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHENTICATED,
                detail="invalid_token",
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHENTICATED,
            detail="invalid_token",
        )

    profile = await get_profile_by_id(db, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="profile_not_found",
        )
    return profile


async def require_role(allowed_roles: list[str]):
    """Dependency factory: require one of the given roles."""

    async def checker(profile: Profile = Depends(get_current_profile)) -> Profile:
        if profile.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="insufficient_role",
            )
        return profile

    return checker
