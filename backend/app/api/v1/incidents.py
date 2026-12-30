"""Incident API routes: list incidents, link/unlink grievances."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile

router = APIRouter(tags=["incidents"])


@router.get("")
async def list_incidents(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List duplicate incident groups."""
    return {
        "items": [],
        "next_cursor": None,
        "has_more": False,
        "message": "incidents endpoint stub",
    }


@router.post("/{incident_id}/link")
async def link_grievance(
    incident_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Link a grievance to an incident group."""
    return {
        "incident_id": incident_id,
        "message": "link endpoint stub",
    }


@router.post("/{incident_id}/unlink")
async def unlink_grievance(
    incident_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Unlink a grievance from an incident group."""
    return {
        "incident_id": incident_id,
        "message": "unlink endpoint stub",
    }
