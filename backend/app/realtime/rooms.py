"""Socket.IO room management: authorised room joins."""

from __future__ import annotations

from uuid import UUID

from app.database.session import get_session_factory
from app.repositories.grievance import get_grievance_by_id
from app.repositories.user import get_citizen_profile, get_officer_profile


async def is_room_authorized(room: str, profile: dict | None) -> bool:
    """Return True only if the authenticated profile may join ``room``.

    Supported room formats (matching frontend ``useRealtime`` usage):
    - ``citizen:<profile_id>``: owner citizen (or admin).
    - ``staff:<profile_id>``: matching officer or admin.
    - ``grievance:<grievance_id>``: owner citizen, department officer (with
      ``can_review_sensitive`` when sensitive), or admin.

    All other room formats are denied by default.
    """
    if not room or not isinstance(room, str) or ":" not in room or not profile:
        return False

    profile_id_str = profile.get("profile_id")
    role = profile.get("role")
    if not profile_id_str or not role:
        return False

    try:
        profile_uuid = UUID(str(profile_id_str))
    except (ValueError, TypeError):
        return False

    prefix, target = room.split(":", 1)
    if not target:
        return False

    if prefix == "citizen":
        if role == "admin":
            return True
        return role == "citizen" and str(profile_uuid) == target

    if prefix == "staff":
        if role == "admin":
            return True
        return role == "officer" and str(profile_uuid) == target

    if prefix == "grievance":
        try:
            grievance_uuid = UUID(target)
        except (ValueError, TypeError):
            return False

        factory = get_session_factory()
        async with factory() as session:
            grievance = await get_grievance_by_id(session, grievance_uuid)
            if grievance is None:
                return False

            if role == "admin":
                return True

            if role == "citizen":
                citizen = await get_citizen_profile(session, profile_uuid)
                return citizen is not None and grievance.citizen_id == citizen.id

            if role == "officer":
                officer = await get_officer_profile(session, profile_uuid)
                if officer is None or officer.department_id is None:
                    return False
                if grievance.current_department_id != officer.department_id:
                    return False
                return bool(not grievance.sensitive or officer.can_review_sensitive)

        return False

    return False


async def join_room(sid: str, room: str, profile: dict | None) -> bool:
    """Return True if a socket is authorised to enter ``room``."""
    return await is_room_authorized(room, profile)


async def leave_room(sid: str, room: str) -> bool:
    """Remove a socket from a room."""
    return True
