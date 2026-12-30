"""Silence & connectivity API routes (Extension 5 - Akash/Shreyas): reminders, unconfirmed queue."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, require_role
from app.core.clock import async_now
from app.core.idempotency import idempotent
from app.models.grievance import Grievance
from app.models.recurrence import Reminder
from app.models.user import Profile
from app.repositories.intake import list_intake_sessions_for_citizen
from app.repositories.user import get_citizen_profile, get_officer_profile
from app.schemas.common import envelope

router = APIRouter(tags=["silence"])


@router.get("/reminders")
async def list_reminders(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List reminders (officer/admin only — Extension 5 server side)."""
    result = await db.execute(select(Reminder).order_by(Reminder.created_at.desc()).limit(50))
    reminders = result.scalars().all()
    return envelope(
        data={
            "items": [
                {
                    "reminder_id": str(r.id),
                    "grievance_id": str(r.grievance_id) if r.grievance_id else None,
                    "intake_session_id": str(r.intake_session_id) if r.intake_session_id else None,
                    "reminder_type": r.reminder_type,
                    "channel": r.channel,
                    "sent_at": r.sent_at.isoformat() if r.sent_at else None,
                }
                for r in reminders
            ],
        },
    )


@router.post("/reminders")
async def create_reminder(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a reminder idempotently (officer/admin only — Extension 5)."""
    from app.services.reminders import create_reminder as svc_create_reminder

    reminder_type = body.get("reminder_type", "draft")
    grievance_id = body.get("grievance_id")
    intake_session_id = body.get("intake_session_id")
    if not grievance_id and not intake_session_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id_or_intake_session_id_required",
        )
    try:
        g_uuid = UUID(str(grievance_id)) if grievance_id else None
        s_uuid = UUID(str(intake_session_id)) if intake_session_id else None
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_uuid",
        )

    async def _create() -> dict:
        reminder = await svc_create_reminder(
            db,
            reminder_type=reminder_type,
            grievance_id=g_uuid,
            intake_session_id=s_uuid,
        )
        await db.commit()
        return {"reminder_id": str(reminder.id), "type": reminder.reminder_type}

    result = await idempotent(
        scope="reminder:create",
        key=f"reminder:{reminder_type}:{g_uuid or s_uuid}",
        run=_create,
    )
    return envelope(data=result)


@router.get("/unconfirmed")
async def get_unconfirmed_queue(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get the 'Unconfirmed' queue for officers (Extension 5, dept & sensitivity scoped)."""
    now = await async_now()
    cutoff_48h = now - timedelta(hours=48)

    query = select(Grievance).where(
        Grievance.status == "RESOLVED",
        Grievance.resolved_at.is_not(None),
        Grievance.resolved_at < cutoff_48h,
    )

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return envelope(data={"items": []})
        query = query.where(Grievance.current_department_id == officer.department_id)
        if not officer.can_review_sensitive:
            query = query.where(Grievance.sensitive.is_(False))

    result = await db.execute(query)
    unconfirmed = result.scalars().all()
    return envelope(
        data={
            "items": [
                {
                    "grievance_id": str(g.id),
                    "tracking_no": g.tracking_no,
                    "citizen_id": str(g.citizen_id),
                    "resolved_at": g.resolved_at.isoformat() if g.resolved_at else None,
                    "days_unconfirmed": (now - g.resolved_at).days if g.resolved_at else 0,
                }
                for g in unconfirmed
            ],
        },
    )


@router.get("/drafts")
async def get_unfinished_drafts(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get unfinished draft reports for the current citizen (Extension 5)."""
    citizen = await get_citizen_profile(db, profile.id)
    if citizen is None:
        return envelope(data={"items": []})

    items, _ = await list_intake_sessions_for_citizen(db, citizen.id, limit=50)
    return envelope(
        data={
            "items": [
                {
                    "session_id": str(s.id),
                    "status": s.status,
                    "language": s.language,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "has_draft": bool(s.draft_payload),
                }
                for s in items
                if s.status == "DRAFT"
            ],
        },
    )
