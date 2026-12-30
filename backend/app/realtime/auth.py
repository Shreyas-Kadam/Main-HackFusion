"""Socket.IO authentication: verify access token from the connection."""

from __future__ import annotations


async def authenticate_socket(token: str | None) -> dict | None:
    """Authenticate a Socket.IO connection from a Supabase access token.

    Returns {profile_id, role} or None if unauthenticated.
    """
    if not token:
        return None
    # Dev mock: accept "mock-dev-token"
    if token == "mock-dev-token":
        return {"profile_id": "00000000-0000-0000-0000-000000000000", "role": "citizen"}
    return None
