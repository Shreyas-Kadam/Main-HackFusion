"""Recurrence findings API routes (Extension 6 - Deepesh): recurring problem detection."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.core.idempotency import idempotent
from app.models.grievance import Grievance
from app.models.recurrence import RecurrenceFinding
from app.models.user import Department, Profile
from app.recurrence.findings import detect_recurrence
from app.schemas.common import envelope

logger = logging.getLogger(__name__)
router = APIRouter(tags=["recurrence"])


@router.get("")
async def list_recurrence_findings(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    taluka: str | None = Query(None),
    locality: str | None = Query(None),
):
    """List recurring-problem findings (Extension 6, officer/admin only)."""
    query = select(RecurrenceFinding)
    if taluka:
        query = query.where(RecurrenceFinding.taluka == taluka)
    if locality:
        query = query.where(RecurrenceFinding.locality == locality)
    result = await db.execute(query)
    findings = result.scalars().all()
    return envelope(
        data={
            "items": [
                {
                    "finding_id": str(f.id),
                    "taluka": f.taluka,
                    "locality": f.locality,
                    "episode_count": f.episode_count,
                    "finding": f.finding,
                    "proposed_inspection": f.proposed_inspection,
                    "officer_decision": f.officer_decision,
                    "reason": f"{f.episode_count} repair episode(s) detected",
                }
                for f in findings
            ],
        },
    )


@router.post("/detect")
async def detect_recurrence_endpoint(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Detect recurrence for a taluka+locality (Extension 6, officer/admin only)."""
    taluka = body.get("taluka")
    locality = body.get("locality")
    category_ids = body.get("category_ids", [])
    report_dates = body.get("report_dates", [])

    if not taluka or not locality:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="taluka and locality required",
        )

    parsed_dates = []
    for d in report_dates:
        try:
            parsed_dates.append(datetime.fromisoformat(d))
        except ValueError:
            logger.debug("Skipping invalid ISO date in recurrence detect: %r", d)

    result = detect_recurrence(
        taluka=taluka,
        locality=locality,
        category_ids=category_ids,
        repair_dates=parsed_dates,
        report_dates=parsed_dates,
    )

    async def _save() -> dict:
        existing = await db.execute(
            select(RecurrenceFinding).where(
                RecurrenceFinding.taluka == taluka,
                RecurrenceFinding.locality == locality,
            )
        )
        existing_finding = existing.scalar_one_or_none()
        if existing_finding:
            existing_finding.episode_count = result["episode_count"]
            existing_finding.finding = result["finding"]
            existing_finding.proposed_inspection = result["proposed_inspection"]
            db.add(existing_finding)
            await db.commit()
            return {"finding_id": str(existing_finding.id), **result}

        finding = RecurrenceFinding(
            taluka=taluka,
            locality=locality,
            episode_count=result["episode_count"],
            finding=result["finding"],
            proposed_inspection=result["proposed_inspection"],
            officer_decision="pending",
        )
        db.add(finding)
        await db.commit()
        return {"finding_id": str(finding.id), **result}

    saved = await idempotent(
        scope="recurrence:detect",
        key=f"recurrence:{taluka}:{locality}",
        run=_save,
    )
    return envelope(data=saved)


@router.post("/{finding_id}/decision")
async def recurrence_decision(
    finding_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Approve or dismiss a recurrence inspection proposal (human officer/admin decision)."""
    try:
        finding_uuid = UUID(str(finding_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_finding_id",
        )

    result = await db.execute(
        select(RecurrenceFinding).where(RecurrenceFinding.id == finding_uuid)
    )
    finding = result.scalar_one_or_none()
    if finding is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="finding_not_found")

    decision = body.get("decision")
    if decision not in ("approved", "dismissed"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_decision")

    finding.officer_decision = decision
    finding.decided_at = datetime.now(UTC)
    db.add(finding)
    await db.commit()

    if decision == "approved":
        grievance_result = await db.execute(
            select(Grievance)
            .where(Grievance.taluka == finding.taluka, Grievance.locality == finding.locality)
            .limit(1)
        )
        grievance = grievance_result.scalar_one_or_none()
        dept_result = await db.execute(select(Department).limit(1))
        department = dept_result.scalar_one_or_none()
        target_dept_id = (
            grievance.current_department_id
            if grievance and grievance.current_department_id
            else (department.id if department else None)
        )
        if grievance and target_dept_id:
            from app.services.work_order import create_work_order_service

            await create_work_order_service(
                db,
                grievance_id=grievance.id,
                department_id=target_dept_id,
                instructions=f"Inspect recurring problem in {finding.taluka}, {finding.locality}",
            )
            await db.commit()

    return envelope(
        data={
            "finding_id": str(finding.id),
            "decision": finding.officer_decision,
        },
    )
