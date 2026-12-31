"""Work order repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import WorkOrder


async def get_work_order(
    session: AsyncSession,
    work_order_id: UUID,
) -> WorkOrder | None:
    result = await session.execute(
        select(WorkOrder).where(WorkOrder.id == work_order_id)
    )
    return result.scalar_one_or_none()


async def create_work_order(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    department_id: UUID,
    assignment_id: UUID | None = None,
    instructions: str | None = None,
    idempotency_key: str | None = None,
) -> WorkOrder:
    work_order = WorkOrder(
        grievance_id=grievance_id,
        department_id=department_id,
        assignment_id=assignment_id,
        instructions=instructions,
        idempotency_key=idempotency_key,
        status="CREATED",
    )
    session.add(work_order)
    await session.flush()
    return work_order


async def list_work_orders_for_grievance(
    session: AsyncSession,
    grievance_id: UUID,
) -> list[WorkOrder]:
    result = await session.execute(
        select(WorkOrder).where(WorkOrder.grievance_id == grievance_id)
    )
    return list(result.scalars().all())
