"""Task domain service (Extension 3 - linked tasks)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import GrievanceTask


async def create_task(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    department_id: UUID,
    owner_officer_id: UUID | None = None,
    deadline=None,
) -> GrievanceTask:
    task = GrievanceTask(
        grievance_id=grievance_id,
        department_id=department_id,
        owner_officer_id=owner_officer_id,
        status="WAITING",
        deadline=deadline,
    )
    session.add(task)
    await session.flush()
    return task


async def get_open_tasks_for_grievance(
    session: AsyncSession,
    grievance_id: UUID,
) -> list[GrievanceTask]:
    from sqlalchemy import select

    result = await session.execute(
        select(GrievanceTask).where(
            GrievanceTask.grievance_id == grievance_id,
            GrievanceTask.status != "DONE",
            GrievanceTask.status != "CANCELLED",
        )
    )
    return list(result.scalars().all())
