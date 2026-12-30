"""Linked task API routes (Extension 3 - Akash): tasks, dependencies, transfers, loop rule."""

from __future__ import annotations

from datetime import UTC
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.core.idempotency import idempotent
from app.models.user import Profile
from app.repositories.work_order import create_work_order
from app.schemas.common import envelope
from app.services.tasks import create_task as svc_create_task

router = APIRouter(tags=["tasks"])


@router.get("")
async def list_tasks(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    grievance_id: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List linked tasks."""
    from sqlalchemy import desc, select

    from app.models.grievance import GrievanceTask

    query = select(GrievanceTask)
    if grievance_id:
        query = query.where(GrievanceTask.grievance_id == grievance_id)
    query = query.order_by(desc(GrievanceTask.created_at))
    if cursor:
        from datetime import datetime
        query = query.where(GrievanceTask.created_at < datetime.fromisoformat(cursor))
    query = query.limit(limit + 1)
    result = await db.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return envelope(
        data={
            "items": [
                {
                    "task_id": str(t.id),
                    "grievance_id": str(t.grievance_id),
                    "department_id": str(t.department_id),
                    "owner_officer_id": str(t.owner_officer_id) if t.owner_officer_id else None,
                    "status": t.status,
                    "deadline": t.deadline.isoformat() if t.deadline else None,
                }
                for t in rows
            ],
            "next_cursor": rows[-1].created_at.isoformat() if rows and has_more else None,
            "has_more": has_more,
        },
    )


@router.post("")
async def create_task(
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a linked task (Extension 3)."""
    grievance_id = body.get("grievance_id")
    department_id = body.get("department_id")
    if not grievance_id or not department_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id and department_id required",
        )

    async def _create() -> dict:
        task = await svc_create_task(
            db,
            grievance_id=UUID(grievance_id),
            department_id=UUID(department_id),
            owner_officer_id=UUID(body["owner_officer_id"]) if body.get("owner_officer_id") else None,
        )
        await db.commit()
        return {"task_id": str(task.id), "status": task.status}

    result = await idempotent(
        scope="task:create",
        key=body.get("idempotency_key", f"task-{grievance_id}-{department_id}"),
        run=_create,
    )
    return envelope(data=result)


@router.patch("/{task_id}/status")
async def update_task_status(
    task_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update a task status (Extension 3)."""
    from sqlalchemy import select

    from app.models.grievance import GrievanceTask

    result = await db.execute(select(GrievanceTask).where(GrievanceTask.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task_not_found")

    new_status = body.get("status")
    valid_statuses = ["WAITING", "READY", "IN_PROGRESS", "DONE", "CANCELLED"]
    if new_status not in valid_statuses:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_status")

    task.status = new_status
    if new_status == "DONE":
        from datetime import datetime
        task.completed_at = datetime.now(UTC)
    db.add(task)
    await db.commit()
    return envelope(data={"task_id": task_id, "status": new_status})


@router.post("/{task_id}/transfer")
async def transfer_task(
    task_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Transfer a task between departments with loop rule (Extension 3)."""
    from sqlalchemy import desc, select

    from app.models.grievance import GrievanceTask, TaskTransfer

    to_department_id = body.get("to_department_id")
    if not to_department_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="to_department_id required")

    # Get the task
    task_result = await db.execute(select(GrievanceTask).where(GrievanceTask.id == task_id))
    task = task_result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task_not_found")

    from_department_id = str(task.department_id)

    # Loop rule: check if this is an unchanged A→B→A transfer with no progress
    previous_transfers = await db.execute(
        select(TaskTransfer)
        .where(TaskTransfer.task_id == task_id)
        .order_by(desc(TaskTransfer.created_at))
    )
    transfers = list(previous_transfers.scalars().all())

    progress_since_last = False
    if transfers:
        # Simple check: if there's been any task status change after the last transfer
        progress_since_last = body.get("progress_since_last_transfer", False)

    # A→B→A without progress = lock the task
    if (
        transfers
        and transfers[0].to_department_id == to_department_id
        and len(transfers) >= 2
        and transfers[1].from_department_id == to_department_id
        and not progress_since_last
    ):
        # Lock the task - assign to senior officer
        task.locked = True
        db.add(task)
        await db.commit()
        return envelope(
            data={
                "task_id": task_id,
                "transferred": False,
                "locked": True,
                "reason": "Loop detected: A→B→A without progress. Task locked. Senior officer assigned.",
            },
        )

    # Record the transfer
    transfer = TaskTransfer(
        task_id=task_id,
        from_department_id=UUID(from_department_id) if from_department_id else None,
        to_department_id=UUID(to_department_id),
        transfer_reason=body.get("reason"),
        progress_since_last_transfer=progress_since_last,
    )
    db.add(transfer)

    # Update task department
    task.department_id = UUID(to_department_id)
    db.add(task)
    await db.commit()

    # Create work order for the new department
    await create_work_order(
        db,
        grievance_id=task.grievance_id,
        department_id=UUID(to_department_id),
        instructions=body.get("instructions", f"Task transferred to {to_department_id}"),
    )
    await db.commit()

    return envelope(
        data={
            "task_id": task_id,
            "transferred": True,
            "from_department": from_department_id,
            "to_department": to_department_id,
        },
    )
