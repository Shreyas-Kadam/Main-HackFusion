"""Analytics API routes: KPIs, SLA breach charts, workload."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.models.user import Profile

router = APIRouter(tags=["analytics"])


@router.get("/summary")
async def analytics_summary(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Dashboard metrics summary."""
    return {
        "total_grievances": 0,
        "open_grievances": 0,
        "resolved_grievances": 0,
        "breached_sla": 0,
        "message": "analytics summary endpoint stub",
    }
