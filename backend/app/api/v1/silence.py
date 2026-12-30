"""Silence & connectivity API routes (Extension 5 - Akash/Shreyas): reminders, unconfirmed queue."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.core.clock import async_now
from app.core.idempotency import idempotent
from app.models.user import Profile
from app.repositories.intake import list_intake_sessions_for_citizen
from app.schemas.common import envelope

router = APIRouter(tags=["silence"])


@router.get("/reminders")
async def list_reminders(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List pending reminders (Extension 5 server side)."""
    from sqlalchemy import select

    from app.models.recurrence import Reminder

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
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a reminder (Extension 5)."""
    from app.services.reminders import create_reminder as svc_create_reminder

    reminder_type = body.get("reminder_type", "draft")
    grievance_id = body.get("grievance_id")
    intake_session_id = body.get("intake_session_id")

    async def _create() -> dict:
        reminder = await svc_create_reminder(
            db,
            reminder_type=reminder_type,
            grievance_id=UUID(grievance_id) if grievance_id else None,
            intake_session_id=UUID(intake_session_id) if intake_session_id else None,
        )
        await db.commit()
        return {"reminder_id": str(reminder.id), "type": reminder.reminder_type}

    result = await idempotent(
        scope="reminder:create",
        key=f"reminder:{reminder_type}:{grievance_id or intake_session_id}",
        run=_create,
    )
    return envelope(data=result)


@router.get("/unconfirmed")
async def get_unconfirmed_queue(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get the 'Unconfirmed' queue for officers (Extension 5)."""
    from sqlalchemy import select

    from app.models.grievance import Grievance

    now = await async_now()
    # Cases resolved but not confirmed by citizen for 48h
    cutoff_48h = now - timedelta(hours=48)

    result = await db.execute(
        select(Grievance).where(
            Grievance.status == "RESOLVED",
            Grievance.resolved_at.is_not(None),
            Grievance.resolved_at < cutoff_48h,
        )
    )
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
    """Get unfinished draft reports (Extension 5 - 'Continue your report')."""
    items, _ = await list_intake_sessions_for_citizen(db, profile.id, limit=50)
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
