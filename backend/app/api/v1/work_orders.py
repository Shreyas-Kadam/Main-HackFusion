"""Work order API routes + mock department webhook callback."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.api.v1.grievances import _ensure_grievance_access
from app.models.grievance import WorkOrder
from app.models.user import Profile
from app.repositories.grievance import get_grievance_by_id
from app.repositories.user import get_officer_profile
from app.schemas.common import envelope
from app.services.work_order import create_work_order_service, mock_webhook_callback

router = APIRouter(tags=["work-orders"])


@router.post("")
async def create_work_order(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a work order for a grievance department (officer/admin scoped)."""
    grievance_id = body.get("grievance_id")
    department_id = body.get("department_id")
    if not grievance_id or not department_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id and department_id required",
        )
    try:
        g_uuid = UUID(str(grievance_id))
        dept_uuid = UUID(str(department_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_uuid",
        )

    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="grievance_not_found",
        )
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None or dept_uuid != officer.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="outside_department_scope",
            )

    work_order = await create_work_order_service(
        db,
        grievance_id=g_uuid,
        department_id=dept_uuid,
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
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Mock department webhook: department reports work completed (officer/admin scoped)."""
    wo_row = (
        await db.execute(select(WorkOrder).where(WorkOrder.id == work_order_id))
    ).scalar_one_or_none()
    if wo_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="work_order_not_found",
        )

    grievance = await get_grievance_by_id(db, wo_row.grievance_id)
    if grievance is not None:
        await _ensure_grievance_access(db, grievance, profile, require_write=True)

    status_value = body.get("status", "COMPLETED")
    if status_value not in ("CREATED", "SENT", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_status",
        )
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
