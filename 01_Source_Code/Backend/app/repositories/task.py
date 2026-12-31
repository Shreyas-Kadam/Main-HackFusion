"""Task repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import GrievanceTask


async def get_task(
    session: AsyncSession,
    task_id: UUID,
) -> GrievanceTask | None:
    result = await session.execute(
        select(GrievanceTask).where(GrievanceTask.id == task_id)
    )
    return result.scalar_one_or_none()
