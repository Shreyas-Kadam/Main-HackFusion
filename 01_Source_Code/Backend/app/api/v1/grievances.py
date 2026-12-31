"""Grievance API routes: create, list, detail, status update, timeline."""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_profile,
    get_db,
    get_settings_dependency,
    require_role,
)
from app.config.settings import Settings
from app.models.grievance import Grievance
from app.models.user import Profile
from app.realtime.events import emit_event
from app.repositories.grievance import (
    get_grievance_by_id,
    list_grievances_for_citizen,
    list_grievances_for_department,
    update_grievance_status,
)
from app.repositories.user import get_citizen_profile, get_officer_profile
from app.schemas.common import envelope
from app.schemas.grievance import (
    AssignmentRequest,
    GrievanceCreate,
    GrievanceDetail,
    GrievanceSummary,
    StatusUpdateRequest,
)
from app.services.assignment import create_assignment
from app.services.audit import write_audit
from app.services.grievance import submit_grievance as svc_submit_grievance
from app.services.grievance import update_status as svc_update_status
from app.services.notification import create_notification

logger = logging.getLogger(__name__)
router = APIRouter(tags=["grievances"])


async def _ensure_grievance_access(
    db: AsyncSession,
    grievance: Grievance,
    profile: Profile,
    *,
    require_write: bool = False,
) -> None:
    """Enforce role, ownership, department scope, and sensitivity rules.

    Deny by default; missing citizen or officer/department associations never
    grant access.
    """
    if profile.role == "admin":
        return

    if profile.role == "citizen":
        if require_write:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="insufficient_role",
            )
        citizen = await get_citizen_profile(db, profile.id)
        if citizen is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="citizen_profile_not_found",
            )
        if grievance.citizen_id != citizen.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="not_your_grievance",
            )
        return

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="officer_department_required",
            )
        if grievance.current_department_id != officer.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="outside_department_scope",
            )
        if grievance.sensitive and not officer.can_review_sensitive:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="sensitive_review_permission_required",
            )
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="insufficient_role",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_grievance_route(
    payload: GrievanceCreate,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    _settings: Annotated[Settings, Depends(get_settings_dependency)],
):
    """Submit a confirmed grievance with idempotency key.

    Runs the full LangGraph workflow via the shared submission service.
    """
    citizen = await get_citizen_profile(db, profile.id)
    if citizen is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="citizen_profile_not_found",
        )

    grievance = await svc_submit_grievance(
        db,
        citizen_id=citizen.id,
        payload=payload,
    )

    return envelope(
        data=GrievanceDetail.model_validate(grievance),
        request_id="req_grievance_create",
    )


@router.get("")
async def list_grievances(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List grievances - role-scoped.

    Citizens see only their own grievances.
    Officers see grievances in their department.
    Admins see all grievances.
    """
    if profile.role == "citizen":
        citizen = await get_citizen_profile(db, profile.id)
        if citizen is None:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})

        items, has_more = await list_grievances_for_citizen(
            db,
            citizen.id,
            limit=limit,
            cursor=cursor,
        )
    elif profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})

        items, has_more = await list_grievances_for_department(
            db,
            officer.department_id,
            limit=limit,
            cursor=cursor,
            include_sensitive=bool(officer.can_review_sensitive),
        )
    elif profile.role == "admin":
        from sqlalchemy import desc, select

        query = select(Grievance).order_by(desc(Grievance.submitted_at), desc(Grievance.id))
        if cursor is not None:
            from datetime import datetime

            cursor_time = datetime.fromisoformat(cursor)
            query = query.where(Grievance.submitted_at < cursor_time)
        query = query.limit(limit + 1)
        result = await db.execute(query)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
        items = rows
    else:
        return envelope(data={"items": [], "next_cursor": None, "has_more": False})

    next_cursor = items[-1].submitted_at.isoformat() if items and has_more else None
    return envelope(
        data={
            "items": [GrievanceSummary.model_validate(i) for i in items],
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
    )


@router.get("/{grievance_id}", response_model=None)
async def get_grievance(
    grievance_id: UUID,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get a single grievance by ID."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    await _ensure_grievance_access(db, grievance, profile, require_write=False)

    return envelope(data=GrievanceDetail.model_validate(grievance))


@router.get("/{grievance_id}/timeline")
async def get_grievance_timeline(
    grievance_id: UUID,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get the status timeline for a grievance."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    await _ensure_grievance_access(db, grievance, profile, require_write=False)

    from sqlalchemy import desc, select

    from app.models.grievance import GrievanceStatusHistory

    result = await db.execute(
        select(GrievanceStatusHistory)
        .where(GrievanceStatusHistory.grievance_id == grievance_id)
        .order_by(desc(GrievanceStatusHistory.created_at))
    )
    history = result.scalars().all()

    return envelope(
        data={
            "grievance_id": str(grievance_id),
            "tracking_no": grievance.tracking_no,
            "timeline": [
                {
                    "from_status": h.from_status,
                    "to_status": h.to_status,
                    "actor_type": h.actor_type,
                    "note": h.note,
                    "created_at": h.created_at.isoformat() if h.created_at else None,
                }
                for h in history
            ],
        },
    )


@router.patch("/{grievance_id}/status")
async def patch_grievance_status(
    grievance_id: UUID,
    payload: StatusUpdateRequest,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update a grievance status (officer/admin scoped)."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    grievance = await svc_update_status(
        db,
        grievance_id,
        payload=payload,
        actor_type="USER",
        actor_id=profile.id,
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await db.commit()
    await db.refresh(grievance)
    try:
        await emit_event(
            room=f"grievance:{grievance.id}",
            event_type="grievance.status_updated",
            payload={
                "grievance_id": str(grievance.id),
                "tracking_no": grievance.tracking_no,
                "status": grievance.status,
            },
        )
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.warning("Realtime status event skipped for grievance %s: %s", grievance.id, exc)
    return envelope(data=GrievanceDetail.model_validate(grievance))


@router.post("/{grievance_id}/assign")
async def assign_grievance(
    grievance_id: UUID,
    payload: AssignmentRequest,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Assign a grievance to a department/officer."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None or payload.department_id != officer.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="outside_department_scope",
            )

    prev_dept = str(grievance.current_department_id) if grievance.current_department_id else None
    prev_officer = str(grievance.current_officer_id) if grievance.current_officer_id else None
    grievance.current_department_id = payload.department_id
    grievance.current_officer_id = payload.officer_id
    await create_assignment(
        db,
        grievance_id=grievance.id,
        department_id=payload.department_id,
        officer_id=payload.officer_id,
        assigned_by_type="USER",
        assigned_by_id=profile.id,
        reason=payload.reason or "assigned",
    )
    await update_grievance_status(
        db,
        grievance,
        new_status=grievance.status,
        actor_type="USER",
        actor_id=profile.id,
        note=payload.reason or "assigned",
    )
    await write_audit(
        db,
        actor_type="USER",
        actor_id=str(profile.id),
        action="assign_grievance",
        entity_type="grievance",
        entity_id=str(grievance.id),
        before_state={"department_id": prev_dept, "officer_id": prev_officer},
        after_state={
            "department_id": str(payload.department_id),
            "officer_id": str(payload.officer_id) if payload.officer_id else None,
        },
        reason=payload.reason or "assigned",
    )
    citizen = await get_citizen_profile(db, grievance.citizen_id)
    recipient_profile_id = citizen.profile_id if citizen is not None else grievance.citizen_id
    await create_notification(
        db,
        recipient_profile_id=recipient_profile_id,
        grievance_id=grievance.id,
        event_type="GRIEVANCE_ASSIGNED",
        title=f"Grievance {grievance.tracking_no} assigned",
        body="Your grievance has been assigned for review and action.",
        payload={"tracking_no": grievance.tracking_no, "status": grievance.status},
    )
    await db.commit()
    await db.refresh(grievance)
    try:
        await emit_event(
            room=f"grievance:{grievance.id}",
            event_type="grievance.assigned",
            payload={
                "grievance_id": str(grievance.id),
                "tracking_no": grievance.tracking_no,
                "status": grievance.status,
            },
        )
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.warning("Realtime assignment event skipped for grievance %s: %s", grievance.id, exc)
    return envelope(data=GrievanceDetail.model_validate(grievance))
