"""Officer API routes: department queue, officers list."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.models.user import Profile

router = APIRouter(tags=["officers"])


@router.get("")
async def list_officers(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List officers in the current department."""
    return {
        "items": [],
        "next_cursor": None,
        "has_more": False,
        "message": "officers endpoint stub",
    }
