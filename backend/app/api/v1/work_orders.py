"""Work order API routes + mock department webhook callback."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile
from app.schemas.common import envelope
from app.services.work_order import create_work_order_service, mock_webhook_callback

router = APIRouter(tags=["work-orders"])


@router.post("")
async def create_work_order(
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a work order for a grievance department."""
    grievance_id = body.get("grievance_id")
    department_id = body.get("department_id")
    if not grievance_id or not department_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id and department_id required",
        )
    work_order = await create_work_order_service(
        db,
        grievance_id=UUID(grievance_id),
        department_id=UUID(department_id),
        instructions=body.get("instructions"),
        idempotency_key=body.get("idempotency_key"),
    )
    await db.commit()
    return envelope(
        data={
            "work_order_id": str(work_order.id),
            "status": work_order.status,
            "department_id": str(work_order.department_id),
        }
    )


@router.post("/{work_order_id}/callback")
async def department_webhook_callback(
    work_order_id: UUID,
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Mock department webhook: department reports work completed."""
    status_value = body.get("status", "COMPLETED")
    work_order = await mock_webhook_callback(
        db,
        work_order_id=work_order_id,
        status=status_value,
        external_reference=body.get("external_reference"),
        notes=body.get("notes"),
    )
    if work_order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="work_order_not_found",
        )
    await db.commit()
    return envelope(
        data={
            "work_order_id": str(work_order.id),
            "status": work_order.status,
            "mock_webhook_status": work_order.mock_webhook_status,
        }
    )
