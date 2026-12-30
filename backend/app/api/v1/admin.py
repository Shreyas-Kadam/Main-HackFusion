"""Admin API routes: users, departments, categories, audit log, system health."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_profile,
    get_db,
    require_role,
)
from app.models.user import Profile

router = APIRouter(tags=["admin"])


@router.get("/dashboard")
async def admin_dashboard(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Admin system-wide dashboard KPIs."""
    return {
        "message": "admin dashboard endpoint stub",
    }


@router.get("/users")
async def list_users(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List users (admin only)."""
    return {
        "items": [],
        "message": "user management endpoint stub",
    }


@router.get("/audit-logs")
async def list_audit_logs(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List audit records (admin only)."""
    return {
        "items": [],
        "next_cursor": None,
        "has_more": False,
        "message": "audit log endpoint stub",
    }


@router.get("/system-health")
async def system_health(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """System health and provider status."""
    return {
        "status": "ok",
        "message": "system health endpoint stub",
    }


@router.get("/demo/clock")
async def demo_clock(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Demo clock override (admin, demo mode only)."""
    from app.core.clock import async_now

    now = await async_now()
    return {
        "status": "ok",
        "now": now.isoformat(),
        "message": "demo clock endpoint",
    }


@router.post("/demo/clock")
async def set_demo_clock_endpoint(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Set the demo clock (admin, demo mode only)."""
    from datetime import datetime

    from app.core.clock import set_demo_clock

    offset_seconds = body.get("offset_seconds", 0)
    fixed_now_str = body.get("fixed_now")
    fixed_now = None
    if fixed_now_str:
        fixed_now = datetime.fromisoformat(fixed_now_str)

    await set_demo_clock(offset_seconds, fixed_now, profile.id)
    await db.commit()
    return {
        "status": "ok",
        "message": "demo clock updated",
    }
