"""Analytics API routes: KPIs, SLA breach charts, workload."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.grievance import Grievance
from app.models.user import Profile
from app.repositories.user import get_citizen_profile, get_officer_profile

router = APIRouter(tags=["analytics"])


def _empty_summary() -> dict[str, int]:
    return {
        "total_grievances": 0,
        "open_grievances": 0,
        "resolved_grievances": 0,
        "breached_sla": 0,
    }


@router.get("/summary")
async def analytics_summary(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Role-, department-, and sensitivity-scoped dashboard metrics summary."""
    if profile.role == "citizen":
        citizen = await get_citizen_profile(db, profile.id)
        if citizen is None:
            return _empty_summary()
        query = select(Grievance).where(Grievance.citizen_id == citizen.id)
    elif profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return _empty_summary()
        query = select(Grievance).where(Grievance.current_department_id == officer.department_id)
        if not officer.can_review_sensitive:
            query = query.where(Grievance.sensitive.is_(False))
    elif profile.role == "admin":
        query = select(Grievance)
    else:
        return _empty_summary()

    rows = list((await db.execute(query)).scalars().all())
    now = datetime.now(UTC)

    open_count = sum(1 for g in rows if g.status not in ("RESOLVED", "CLOSED"))
    resolved = sum(1 for g in rows if g.status == "RESOLVED")
    breached = 0
    for g in rows:
        if g.sla_due_at is not None and g.status not in ("RESOLVED", "CLOSED"):
            due = g.sla_due_at if g.sla_due_at.tzinfo else g.sla_due_at.replace(tzinfo=UTC)
            if due < now:
                breached += 1

    return {
        "total_grievances": len(rows),
        "open_grievances": open_count,
        "resolved_grievances": resolved,
        "breached_sla": breached,
    }
