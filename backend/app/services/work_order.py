"""Work order domain service: create work orders, mock department webhook callback."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import async_now
from app.core.idempotency import idempotent
from app.models.grievance import WorkOrder
from app.repositories.work_order import create_work_order, get_work_order


async def create_work_order_service(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    department_id: UUID,
    assignment_id: UUID | None = None,
    instructions: str | None = None,
    idempotency_key: str | None = None,
) -> WorkOrder:
    """Create a work order with idempotency protection.

    Sends a mock department webhook (no real external call by default).
    """
    async def _create() -> dict:
        work_order = await create_work_order(
            session,
            grievance_id=grievance_id,
            department_id=department_id,
            assignment_id=assignment_id,
            instructions=instructions,
            idempotency_key=idempotency_key,
        )
        await session.commit()
        return {
            "id": str(work_order.id),
            "status": work_order.status,
            "department_id": str(work_order.department_id),
        }

    result = await idempotent(
        scope="work_order:create",
        key=idempotency_key or f"wo:{grievance_id}:{department_id}",
        run=_create,
    )
    return await get_work_order(session, UUID(result["id"]))


async def mock_webhook_callback(
    session: AsyncSession,
    *,
    work_order_id: UUID,
    status: str,  # COMPLETED, FAILED
    external_reference: str | None = None,
    notes: str | None = None,
) -> WorkOrder | None:
    """Mock department reports work completed via webhook.

    In production this would be a signed webhook from the department system.
    For the demo, it's a mock endpoint that updates work order status.
    """
    from sqlalchemy import select
    from datetime import datetime, timezone

    result = await session.execute(
        select(WorkOrder).where(WorkOrder.id == work_order_id)
    )
    work_order = result.scalar_one_or_none()
    if work_order is None:
        return None

    work_order.status = status
    work_order.mock_webhook_status = status
    work_order.external_reference = external_reference
    work_order.completed_at = datetime.now(timezone.utc) if status == "COMPLETED" else None
    if notes:
        work_order.payload = {**(work_order.payload or {}), "callback_notes": notes}
    session.add(work_order)
    await session.flush()
    await session.commit()
    return work_order
