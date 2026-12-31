"""Assignment domain service."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import Assignment


async def create_assignment(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    department_id: UUID,
    officer_id: UUID | None = None,
    assigned_by_type: str = "SYSTEM",
    assigned_by_id: UUID | None = None,
    reason: str | None = None,
) -> Assignment:
    assignment = Assignment(
        grievance_id=grievance_id,
        department_id=department_id,
        officer_id=officer_id,
        assigned_by_type=assigned_by_type,
        assigned_by_id=assigned_by_id,
        reason=reason,
    )
    session.add(assignment)
    await session.flush()
    return assignment
