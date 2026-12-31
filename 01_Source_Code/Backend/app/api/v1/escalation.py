"""Escalation API routes (Extension 7 - Shubham): duty → supervisor → senior ladder."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, require_role
from app.api.v1.grievances import _ensure_grievance_access
from app.core.clock import async_now
from app.core.idempotency import idempotent
from app.models.grievance import Grievance
from app.models.user import Profile
from app.repositories.escalation import create_sla_escalation, list_sla_escalations
from app.repositories.grievance import get_grievance_by_id
from app.schemas.common import envelope

router = APIRouter(tags=["escalation"])


@router.post("/scan")
async def trigger_sla_scan(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Trigger an SLA risk scan with demo-clock awareness (officer/admin only)."""
    now = await async_now()
    query = select(Grievance).where(
        Grievance.status.in_(["SUBMITTED", "IN_REVIEW", "ASSIGNED", "IN_PROGRESS"]),
        Grievance.sla_due_at.is_not(None),
        Grievance.sla_due_at < now,
    )
    if profile.role == "officer":
        from app.repositories.user import get_officer_profile

        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return envelope(data={"scanned": 0, "escalated": 0})
        query = query.where(Grievance.current_department_id == officer.department_id)

    result = await db.execute(query)
    breached = list(result.scalars().all())

    escalated = 0
    for g in breached:
        idem_key = f"escalation:{g.id}:missed"

        async def _escalate(grievance=g, key=idem_key):
            escalation = await create_sla_escalation(
                db,
                grievance_id=grievance.id,
                escalation_level=1,
                reason="SLA deadline missed",
                triggered_by="SLA_SCAN",
                idempotency_key=key,
            )
            await db.flush()
            return {"escalation_id": str(escalation.id), "level": escalation.escalation_level}

        result_esc = await idempotent(
            scope="escalation:scan",
            key=idem_key,
            run=_escalate,
        )
        if result_esc:
            escalated += 1

    await db.commit()
    return envelope(
        data={
            "scanned": len(breached),
            "escalated": escalated,
        },
    )


@router.get("/{grievance_id}")
async def get_escalations(
    grievance_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get escalation history for a grievance (access-checked)."""
    try:
        g_uuid = UUID(str(grievance_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_grievance_id",
        )
    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await _ensure_grievance_access(db, grievance, profile, require_write=False)

    escalations = await list_sla_escalations(db, grievance_id=g_uuid)
    return envelope(
        data={
            "items": [
                {
                    "escalation_id": str(e.id),
                    "level": e.escalation_level,
                    "reason": e.reason,
                    "triggered_by": e.triggered_by,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in escalations
            ],
        },
    )


@router.post("/{grievance_id}/escalate")
async def escalate_grievance(
    grievance_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Manually escalate a grievance up the ladder (officer/admin, access-checked)."""
    try:
        g_uuid = UUID(str(grievance_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_grievance_id",
        )

    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    existing = await list_sla_escalations(db, grievance_id=g_uuid)
    current_level = max((e.escalation_level for e in existing), default=0)
    new_level = min(current_level + 1, 3)
    trigger_key = body.get("trigger_key", f"manual:{g_uuid}:L{new_level}")

    async def _escalate() -> dict:
        escalation = await create_sla_escalation(
            db,
            grievance_id=grievance.id,
            escalation_level=new_level,
            reason=body.get("reason", "Manual escalation"),
            triggered_by="MANUAL",
            idempotency_key=trigger_key,
        )
        await db.flush()
        return {
            "escalation_id": str(escalation.id),
            "old_level": current_level,
            "new_level": new_level,
        }

    escalation_result = await idempotent(
        scope="escalation:manual",
        key=trigger_key,
        run=_escalate,
    )
    await db.commit()
    return envelope(data=escalation_result)
