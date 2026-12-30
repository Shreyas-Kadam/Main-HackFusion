"""Linked task API routes (Extension 3 - Akash): tasks, dependencies, transfers, loop rule."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.api.v1.grievances import _ensure_grievance_access
from app.core.idempotency import idempotent
from app.models.grievance import GrievanceTask, TaskTransfer
from app.models.user import Profile
from app.repositories.grievance import get_grievance_by_id
from app.repositories.user import get_officer_profile
from app.repositories.work_order import create_work_order
from app.schemas.common import envelope
from app.services.audit import write_audit
from app.services.tasks import create_task as svc_create_task

router = APIRouter(tags=["tasks"])


def _parse_uuid(raw: str, detail: str) -> UUID:
    try:
        return UUID(str(raw))
    except (ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.get("")
async def list_tasks(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    grievance_id: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List linked tasks (scoped to officer department or admin)."""
    query = select(GrievanceTask)

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})
        query = query.where(GrievanceTask.department_id == officer.department_id)
        if not officer.can_review_sensitive:
            from app.models.grievance import Grievance

            sens_grievances = (
                await db.execute(select(Grievance).where(Grievance.sensitive.is_(True)))
            ).scalars().all()
            sens_ids = [g.id for g in sens_grievances]
            if sens_ids:
                query = query.where(GrievanceTask.grievance_id.notin_(sens_ids))

    if grievance_id:
        g_uuid = _parse_uuid(grievance_id, "invalid_grievance_id")
        query = query.where(GrievanceTask.grievance_id == g_uuid)

    query = query.order_by(desc(GrievanceTask.created_at))
    if cursor:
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
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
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
    g_uuid = _parse_uuid(grievance_id, "invalid_grievance_id")
    dept_uuid = _parse_uuid(department_id, "invalid_department_id")

    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    owner_uuid = (
        _parse_uuid(body["owner_officer_id"], "invalid_owner_officer_id")
        if body.get("owner_officer_id")
        else None
    )

    async def _create() -> dict:
        task = await svc_create_task(
            db,
            grievance_id=g_uuid,
            department_id=dept_uuid,
            owner_officer_id=owner_uuid,
        )
        await write_audit(
            db,
            actor_type="USER",
            actor_id=str(profile.id),
            action="create_task",
            entity_type="grievance_task",
            entity_id=str(task.id),
            reason="linked task created",
        )
        await db.commit()
        return {"task_id": str(task.id), "status": task.status}

    result = await idempotent(
        scope="task:create",
        key=body.get("idempotency_key", f"task-{g_uuid}-{dept_uuid}"),
        run=_create,
    )
    return envelope(data=result)


@router.patch("/{task_id}/status")
async def update_task_status(
    task_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update a task status (Extension 3)."""
    t_uuid = _parse_uuid(task_id, "invalid_task_id")

    result = await db.execute(select(GrievanceTask).where(GrievanceTask.id == t_uuid))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task_not_found")

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None or task.department_id != officer.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="outside_department_scope",
            )
        parent = await get_grievance_by_id(db, task.grievance_id)
        if parent is not None and parent.sensitive and not officer.can_review_sensitive:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="sensitive_review_permission_required",
            )

    new_status = body.get("status")
    valid_statuses = ["WAITING", "READY", "IN_PROGRESS", "DONE", "CANCELLED"]
    if new_status not in valid_statuses:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_status")

    old_status = task.status
    task.status = new_status
    if new_status == "DONE":
        task.completed_at = datetime.now(UTC)
    db.add(task)
    await write_audit(
        db,
        actor_type="USER",
        actor_id=str(profile.id),
        action="update_task_status",
        entity_type="grievance_task",
        entity_id=str(task.id),
        before_state={"status": old_status},
        after_state={"status": new_status},
        reason=body.get("note", "task status updated"),
    )
    await db.commit()
    return envelope(data={"task_id": str(task.id), "status": new_status})


@router.post("/{task_id}/transfer")
async def transfer_task(
    task_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Transfer a task between departments with loop rule (Extension 3)."""
    t_uuid = _parse_uuid(task_id, "invalid_task_id")
    to_department_id = body.get("to_department_id")
    if not to_department_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="to_department_id required",
        )
    to_dept_uuid = _parse_uuid(to_department_id, "invalid_to_department_id")

    task_result = await db.execute(select(GrievanceTask).where(GrievanceTask.id == t_uuid))
    task = task_result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="task_not_found")

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None or task.department_id != officer.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="outside_department_scope",
            )
        parent = await get_grievance_by_id(db, task.grievance_id)
        if parent is not None and parent.sensitive and not officer.can_review_sensitive:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="sensitive_review_permission_required",
            )

    from_dept_uuid = task.department_id

    # Loop rule: detect A -> B -> A transfer without progress using UUID equality
    previous_transfers = await db.execute(
        select(TaskTransfer)
        .where(TaskTransfer.task_id == t_uuid)
        .order_by(desc(TaskTransfer.created_at))
    )
    transfers = list(previous_transfers.scalars().all())
    progress_since_last = bool(body.get("progress_since_last_transfer", False)) if transfers else False

    is_ab_a_loop = bool(
        transfers
        and transfers[0].from_department_id == to_dept_uuid
        and transfers[0].to_department_id == from_dept_uuid
        and not progress_since_last
    )
    if is_ab_a_loop:
        task.status = "WAITING"
        db.add(task)
        await write_audit(
            db,
            actor_type="USER",
            actor_id=str(profile.id),
            action="task_transfer_loop_locked",
            entity_type="grievance_task",
            entity_id=str(task.id),
            reason="Loop detected: A->B->A without progress",
        )
        await db.commit()
        return envelope(
            data={
                "task_id": str(task.id),
                "transferred": False,
                "locked": True,
                "reason": "Loop detected: A→B→A without progress. Task held for senior officer.",
            },
        )

    transfer = TaskTransfer(
        task_id=t_uuid,
        from_department_id=from_dept_uuid,
        to_department_id=to_dept_uuid,
        transfer_reason=body.get("reason"),
        progress_since_last_transfer=progress_since_last,
    )
    db.add(transfer)

    task.department_id = to_dept_uuid
    db.add(task)
    await write_audit(
        db,
        actor_type="USER",
        actor_id=str(profile.id),
        action="transfer_task",
        entity_type="grievance_task",
        entity_id=str(task.id),
        before_state={"department_id": str(from_dept_uuid)},
        after_state={"department_id": str(to_dept_uuid)},
        reason=body.get("reason") or "department hand-off",
    )
    await db.commit()

    await create_work_order(
        db,
        grievance_id=task.grievance_id,
        department_id=to_dept_uuid,
        instructions=body.get("instructions", f"Task transferred to {to_dept_uuid}"),
    )
    await db.commit()

    return envelope(
        data={
            "task_id": str(task.id),
            "transferred": True,
            "from_department": str(from_dept_uuid),
            "to_department": str(to_dept_uuid),
        },
    )
