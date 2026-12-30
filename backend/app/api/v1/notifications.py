"""Notification API routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.notification import Notification
from app.models.user import Profile
from app.repositories.notification import list_notifications as repo_list_notifications
from app.schemas.common import envelope

router = APIRouter(tags=["notifications"])


@router.get("")
async def list_notifications(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List the current authenticated user's notifications."""
    items, has_more = await repo_list_notifications(
        db,
        recipient_profile_id=profile.id,
        limit=limit,
        cursor=cursor,
    )
    next_cursor = items[-1].created_at.isoformat() if items and has_more else None
    return envelope(
        data={
            "items": [
                {
                    "notification_id": str(n.id),
                    "grievance_id": str(n.grievance_id) if n.grievance_id else None,
                    "event_type": n.event_type,
                    "title": n.title,
                    "body": n.body,
                    "read_at": n.read_at.isoformat() if n.read_at else None,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                }
                for n in items
            ],
            "next_cursor": next_cursor,
            "has_more": has_more,
        }
    )


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Mark one of the current user's notifications as read."""
    try:
        n_uuid = UUID(str(notification_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_notification_id",
        )

    result = await db.execute(select(Notification).where(Notification.id == n_uuid))
    notification = result.scalar_one_or_none()
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="notification_not_found",
        )
    if notification.recipient_profile_id != profile.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="not_your_notification",
        )

    if notification.read_at is None:
        notification.read_at = datetime.now(UTC)
        db.add(notification)
        await db.commit()

    return envelope(
        data={
            "notification_id": str(notification.id),
            "status": "read",
            "read_at": notification.read_at.isoformat() if notification.read_at else None,
        }
    )
