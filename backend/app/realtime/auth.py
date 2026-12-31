"""Socket.IO authentication: verify access token from the connection."""

from __future__ import annotations

from uuid import UUID

from jwt import PyJWTError

from app.api.deps import DEV_TOKENS, decode_supabase_jwt
from app.config.settings import get_settings
from app.database.session import get_session_factory
from app.repositories.user import get_profile_by_id


async def authenticate_socket(token: str | None) -> dict | None:
    """Authenticate a Socket.IO connection from a Supabase access token.

    Returns {profile_id, role} or None if unauthenticated.
    """
    if not token:
        return None

    settings = get_settings()
    if settings.app_env == "development" and settings.demo_mode and token in DEV_TOKENS:
        dev_info = DEV_TOKENS[token]
        return {
            "profile_id": str(dev_info["profile_id"]),
            "role": dev_info["role"],
        }

    if not settings.supabase_jwks_url:
        return None

    try:
        payload = decode_supabase_jwt(token)
        if payload.get("is_anonymous") is True:
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
        profile_uuid = UUID(user_id)
        factory = get_session_factory()
        async with factory() as session:
            profile = await get_profile_by_id(session, profile_uuid)
            if profile is None:
                return None
            return {
                "profile_id": str(profile.id),
                "role": profile.role,
            }
    except (PyJWTError, ValueError, RuntimeError):
        return None
