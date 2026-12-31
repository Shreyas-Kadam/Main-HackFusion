"""Admin API routes: users, departments, categories, audit log, system health."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_db,
    require_role,
)
from app.models.audit import AuditLog
from app.models.grievance import Grievance
from app.models.user import Department, OfficerProfile, Profile
from app.policy.authorize import authorize
from app.repositories.user import get_officer_profile, get_profile_by_id
from app.schemas.auth import AdminUserRoleUpdate
from app.services.audit import write_audit

router = APIRouter(tags=["admin"])


@router.get("/dashboard")
async def admin_dashboard(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Admin system-wide dashboard KPIs."""
    grievances = list((await db.execute(select(Grievance))).scalars().all())
    users = list((await db.execute(select(Profile))).scalars().all())
    now = datetime.now(UTC)

    open_count = sum(1 for g in grievances if g.status not in ("RESOLVED", "CLOSED"))
    resolved = sum(1 for g in grievances if g.status == "RESOLVED")
    sensitive_count = sum(1 for g in grievances if g.sensitive)
    breached = 0
    for g in grievances:
        if g.sla_due_at is not None and g.status not in ("RESOLVED", "CLOSED"):
            due = g.sla_due_at if g.sla_due_at.tzinfo else g.sla_due_at.replace(tzinfo=UTC)
            if due < now:
                breached += 1

    return {
        "total_grievances": len(grievances),
        "open_grievances": open_count,
        "resolved_grievances": resolved,
        "sensitive_grievances": sensitive_count,
        "breached_sla": breached,
        "total_users": len(users),
    }


@router.get("/users")
async def list_users(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List users (admin only)."""
    rows = list((await db.execute(select(Profile).order_by(desc(Profile.created_at)))).scalars().all())
    return {
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "display_name": u.display_name,
                "role": u.role,
                "email_verified_at": u.email_verified_at.isoformat() if u.email_verified_at else None,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in rows
        ],
    }


def _serialize_officer_profile(officer: OfficerProfile | None) -> dict | None:
    if officer is None:
        return None
    return {
        "id": str(officer.id),
        "department_id": str(officer.department_id) if officer.department_id else None,
        "officer_level": officer.officer_level,
        "can_review_sensitive": bool(officer.can_review_sensitive),
        "is_department_head": bool(officer.is_department_head),
    }


@router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: UUID,
    payload: AdminUserRoleUpdate,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Promote/demote a user and manage officer department/level scope (admin only)."""
    try:
        await authorize(
            actor_type="admin",
            actor_id=str(profile.id),
            action="manage_officers",
            db=db,
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="insufficient_role",
        )

    if user_id == profile.id and payload.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="cannot_demote_self",
        )

    target = await get_profile_by_id(db, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user_not_found",
        )

    existing_officer = await get_officer_profile(db, target.id)
    before_state = {
        "role": target.role,
        "officer_profile": _serialize_officer_profile(existing_officer),
    }

    updated_officer: OfficerProfile | None = existing_officer
    if payload.role == "officer":
        raw_dept_id = (
            payload.department_id
            if payload.department_id is not None
            else (str(existing_officer.department_id) if existing_officer and existing_officer.department_id else None)
        )
        if not raw_dept_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="department_id_required",
            )
        try:
            dept_uuid = UUID(raw_dept_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="invalid_department_id",
            )

        dept = (
            await db.execute(select(Department).where(Department.id == dept_uuid))
        ).scalar_one_or_none()
        if dept is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="department_not_found",
            )
        if not dept.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="department_inactive",
            )

        officer_level = (
            payload.officer_level
            if payload.officer_level is not None
            else (existing_officer.officer_level if existing_officer else "duty")
        )
        can_review_sensitive = (
            payload.can_review_sensitive
            if payload.can_review_sensitive is not None
            else (bool(existing_officer.can_review_sensitive) if existing_officer else False)
        )
        is_department_head = (
            payload.is_department_head
            if payload.is_department_head is not None
            else (bool(existing_officer.is_department_head) if existing_officer else False)
        )

        if existing_officer is None:
            updated_officer = OfficerProfile(
                id=target.id,
                profile_id=target.id,
                department_id=dept.id,
                officer_level=officer_level,
                can_review_sensitive=can_review_sensitive,
                is_department_head=is_department_head,
            )
        else:
            existing_officer.department_id = dept.id
            existing_officer.officer_level = officer_level
            existing_officer.can_review_sensitive = can_review_sensitive
            existing_officer.is_department_head = is_department_head
            updated_officer = existing_officer
        db.add(updated_officer)
    elif existing_officer is not None:
        await db.delete(existing_officer)
        updated_officer = None

    target.role = payload.role
    db.add(target)
    await db.flush()

    after_state = {
        "role": target.role,
        "officer_profile": _serialize_officer_profile(updated_officer),
    }
    await write_audit(
        db,
        actor_type="admin",
        actor_id=profile.id,
        action="manage_officers",
        entity_type="profile",
        entity_id=str(target.id),
        before_state=before_state,
        after_state=after_state,
        reason=payload.reason or "admin_role_update",
        outcome="SUCCESS",
    )
    await db.commit()

    return {
        "id": str(target.id),
        "email": target.email,
        "display_name": target.display_name,
        "role": target.role,
        "email_verified_at": target.email_verified_at.isoformat() if target.email_verified_at else None,
        "created_at": target.created_at.isoformat() if target.created_at else None,
        "officer_profile": _serialize_officer_profile(updated_officer),
    }


@router.get("/audit-logs")
async def list_audit_logs(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List audit records (admin only)."""
    query = select(AuditLog).order_by(desc(AuditLog.created_at))
    if cursor:
        query = query.where(AuditLog.created_at < datetime.fromisoformat(cursor))
    query = query.limit(limit + 1)
    result = await db.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return {
        "items": [
            {
                "id": str(a.id),
                "actor_type": a.actor_type,
                "actor_id": a.actor_id,
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "reason": a.reason,
                "outcome": a.outcome,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ],
        "next_cursor": rows[-1].created_at.isoformat() if rows and has_more else None,
        "has_more": has_more,
    }


@router.get("/system-health")
async def system_health(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """System health and provider status."""
    from app.config.settings import get_settings

    settings = get_settings()
    return {
        "status": "ok",
        "llm_mode": settings.llm_mode,
        "demo_mode": settings.demo_mode,
        "database": "connected",
    }


@router.get("/demo/clock")
async def demo_clock(
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Demo clock override (admin, demo mode only)."""
    from app.core.clock import async_now

    now = await async_now()
    return {
        "status": "ok",
        "now": now.isoformat(),
        "message": "demo clock endpoint",
    }


@router.post("/demo/clock")
async def set_demo_clock_endpoint(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Set the demo clock (admin, demo mode only)."""
    from app.core.clock import set_demo_clock

    offset_seconds = body.get("offset_seconds", 0)
    fixed_now_str = body.get("fixed_now")
    fixed_now = None
    if fixed_now_str:
        fixed_now = datetime.fromisoformat(fixed_now_str)

    await set_demo_clock(offset_seconds, fixed_now, profile.id)
    await db.commit()
    return {
        "status": "ok",
        "message": "demo clock updated",
    }
