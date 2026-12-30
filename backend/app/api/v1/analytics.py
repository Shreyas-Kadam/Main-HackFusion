"""Analytics API routes: KPIs, SLA breach charts, workload."""

from __future__ import annotations

from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile

router = APIRouter(tags=["analytics"])


@router.get("/summary")
async def analytics_summary(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Dashboard metrics summary."""
    from sqlalchemy import func, select

    from app.models.grievance import Grievance

    # Base query - role-scoped
    if profile.role == "citizen":
        from app.repositories.user import get_citizen_profile

        citizen = await get_citizen_profile(db, profile.id)
        if citizen is None:
            return {
                "total_grievances": 0,
                "open_grievances": 0,
                "resolved_grievances": 0,
                "breached_sla": 0,
            }
        base = select(Grievance).where(Grievance.citizen_id == citizen.id)
    elif profile.role in ("officer", "admin"):
        from app.repositories.user import get_officer_profile

        officer = await get_officer_profile(db, profile.id)
        if profile.role == "officer" and officer and officer.department_id:
            base = select(Grievance).where(
                Grievance.current_department_id == officer.department_id
            )
        else:
            base = select(Grievance)
    else:
        base = select(Grievance)

    total_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = total_result.scalar() or 0

    open_result = await db.execute(
        select(func.count()).select_from(
            base.where(Grievance.status.notin_(["RESOLVED", "CLOSED"])).subquery()
        )
    )
    open_count = open_result.scalar() or 0

    resolved_result = await db.execute(
        select(func.count()).select_from(
            base.where(Grievance.status == "RESOLVED").subquery()
        )
    )
    resolved = resolved_result.scalar() or 0

    # Breached SLA: grievances past their due date and not resolved
    from datetime import datetime

    now = datetime.now(UTC)
    breached_result = await db.execute(
        select(func.count()).select_from(
            base.where(
                Grievance.sla_due_at.is_not(None),
                Grievance.sla_due_at < now,
                Grievance.status.notin_(["RESOLVED", "CLOSED"]),
            ).subquery()
        )
    )
    breached = breached_result.scalar() or 0

    return {
        "total_grievances": total,
        "open_grievances": open_count,
        "resolved_grievances": resolved,
        "breached_sla": breached,
    }
