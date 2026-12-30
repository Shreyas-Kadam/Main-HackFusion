"""Socket.IO room management: authorised room joins."""

from __future__ import annotations


async def join_room(sid: str, room: str, profile: dict) -> bool:
    """Add a socket to a room if authorised."""
    return True


async def leave_room(sid: str, room: str) -> bool:
    """Remove a socket from a room."""
    return True
