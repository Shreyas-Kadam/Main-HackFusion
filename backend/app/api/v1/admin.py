"""Admin API routes: users, departments, categories, audit log, system health."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.models.user import Profile

router = APIRouter(tags=["admin"])


@router.get("/dashboard")
async def admin_dashboard(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Admin system-wide dashboard KPIs."""
    return {
        "message": "admin dashboard endpoint stub",
    }


@router.get("/users")
async def list_users(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """List users (admin only)."""
    return {
        "items": [],
        "message": "user management endpoint stub",
    }


@router.get("/audit-logs")
async def list_audit_logs(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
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
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """System health and provider status."""
    return {
        "status": "ok",
        "message": "system health endpoint stub",
    }
