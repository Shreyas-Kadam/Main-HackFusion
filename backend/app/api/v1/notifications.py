"""Notification API routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile

router = APIRouter(tags=["notifications"])


@router.get("")
async def list_notifications(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List the current user's notifications."""
    return {
        "items": [],
        "next_cursor": None,
        "has_more": False,
        "message": "notifications endpoint stub",
    }


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Mark a notification as read."""
    return {
        "notification_id": notification_id,
        "status": "read",
        "message": "notification read endpoint stub",
    }
