"""Repair evidence API routes (Extension 4 - Deepesh): photo checks and verdict."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, require_role
from app.api.v1.grievances import _ensure_grievance_access
from app.core.idempotency import idempotent
from app.evidence.fingerprint import compute_fingerprint
from app.evidence.verdict import verify_evidence
from app.models.user import Profile
from app.repositories.evidence import create_repair_evidence, get_repair_evidence
from app.repositories.grievance import get_grievance_by_id
from app.schemas.common import envelope

router = APIRouter(tags=["evidence"])


@router.post("/{grievance_id}/submit")
async def submit_evidence(
    grievance_id: str,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Submit repair photos for evidence check (Extension 4)."""
    try:
        grievance_uuid = UUID(grievance_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_grievance_id",
        )
    grievance = await get_grievance_by_id(db, grievance_uuid)
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="grievance_not_found",
        )
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    photo_before_url = body.get("photo_before_url")
    photo_after_url = body.get("photo_after_url")
    location_before = body.get("location_before", {})
    location_after = body.get("location_after", {})

    async def _verify() -> dict:
        # In mock mode, use deterministic fingerprint comparison
        verdict_result = await verify_evidence(
            grievance_id=grievance_id,
            evidence_id=f"ev-{grievance_id}",
            before_bytes=photo_before_url.encode() if photo_before_url else None,
            after_bytes=photo_after_url.encode() if photo_after_url else None,
            before_location=location_before,
            after_location=location_after,
        )
        return verdict_result

    result = await idempotent(
        scope="evidence:verify",
        key=f"ev-{grievance_id}",
        run=_verify,
    )

    # Persist evidence record
    evidence = await create_repair_evidence(
        db,
        grievance_id=UUID(grievance_id),
        photo_before_url=photo_before_url,
        photo_after_url=photo_after_url,
        fingerprint_before=compute_fingerprint(photo_before_url.encode()) if photo_before_url else None,
        fingerprint_after=compute_fingerprint(photo_after_url.encode()) if photo_after_url else None,
        location_before=location_before,
        location_after=location_after,
        verdict=result.get("verdict", "NEEDS_MORE_EVIDENCE"),
    )
    await db.commit()

    return envelope(data={**result, "evidence_id": str(evidence.id)})


@router.get("/{grievance_id}/verdict")
async def get_evidence_verdict(
    grievance_id: str,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get the evidence verdict for a grievance."""
    try:
        grievance_uuid = UUID(grievance_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_grievance_id",
        )
    grievance = await get_grievance_by_id(db, grievance_uuid)
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="grievance_not_found",
        )
    await _ensure_grievance_access(db, grievance, profile, require_write=False)

    evidence = await get_repair_evidence(db, grievance_id=grievance_uuid)
    if evidence is None:
        return envelope(
            data={
                "grievance_id": grievance_id,
                "verdict": "PENDING",
                "matched": [],
                "suspicious": [],
                "uncertain": ["No evidence submitted yet"],
            },
        )
    return envelope(
        data={
            "grievance_id": grievance_id,
            "verdict": evidence.verdict,
            "reasons": evidence.reasons if isinstance(evidence.reasons, list) else [],
            "checked_at": evidence.checked_at.isoformat() if evidence.checked_at else None,
        },
    )
