"""Category and department master endpoints (top-level, no /admin prefix)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile

router = APIRouter(tags=["catalog"])


@router.get("/categories")
async def list_categories(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List active grievance categories."""
    from sqlalchemy import select

    from app.models.grievance import GrievanceCategory

    result = await db.execute(
        select(GrievanceCategory).where(GrievanceCategory.is_active == True)
    )
    categories = result.scalars().all()
    return {
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "department_id": str(c.department_id) if c.department_id else None,
                "sla_days": c.sla_days,
                "sensitive": c.sensitive,
                "identity_hiding": c.identity_hiding,
                "allow_auto_resolve": c.allow_auto_resolve,
                "priority_default": c.priority_default,
            }
            for c in categories
        ],
    }


@router.get("/departments")
async def list_departments(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List active departments."""
    from sqlalchemy import select

    from app.models.user import Department

    result = await db.execute(select(Department).where(Department.is_active == True))
    departments = result.scalars().all()
    return {
        "items": [
            {
                "id": str(d.id),
                "code": d.code,
                "name": d.name,
                "jurisdiction": d.jurisdiction,
                "is_active": d.is_active,
            }
            for d in departments
        ],
    }
