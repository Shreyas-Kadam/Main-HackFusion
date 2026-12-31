"""Officer API routes: department-scoped officer directory."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.models.user import OfficerProfile, Profile
from app.repositories.user import get_officer_profile
from app.schemas.common import envelope

router = APIRouter(tags=["officers"])


@router.get("")
async def list_officers(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List officers scoped to the caller's department (all departments for admin)."""
    query = select(OfficerProfile)

    if profile.role == "officer":
        caller = await get_officer_profile(db, profile.id)
        if caller is None or caller.department_id is None:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})
        query = query.where(OfficerProfile.department_id == caller.department_id)

    query = query.limit(limit + 1)
    result = await db.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]

    profiles_by_id: dict = {}
    if rows:
        prof_rows = (
            await db.execute(
                select(Profile).where(Profile.id.in_([o.profile_id for o in rows]))
            )
        ).scalars().all()
        profiles_by_id = {p.id: p for p in prof_rows}

    return envelope(
        data={
            "items": [
                {
                    "officer_id": str(o.id),
                    "profile_id": str(o.profile_id),
                    "display_name": (
                        profiles_by_id[o.profile_id].display_name
                        if o.profile_id in profiles_by_id
                        else None
                    ),
                    "department_id": str(o.department_id) if o.department_id else None,
                    "officer_level": o.officer_level,
                    "can_review_sensitive": o.can_review_sensitive,
                    "is_department_head": o.is_department_head,
                }
                for o in rows
            ],
            "next_cursor": None,
            "has_more": has_more,
        }
    )
