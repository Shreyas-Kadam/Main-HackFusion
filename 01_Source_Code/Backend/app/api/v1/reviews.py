"""Human review queue API routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.models.grievance import Grievance
from app.models.review import HumanReview
from app.models.user import Profile
from app.repositories.grievance import get_grievance_by_id
from app.repositories.user import get_officer_profile
from app.schemas.common import envelope
from app.services.review import create_review_request, decide_review

router = APIRouter(tags=["reviews"])


@router.get("")
async def list_reviews(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List pending human review requests (officer/admin scoped)."""
    from sqlalchemy import desc, select

    query = select(HumanReview).order_by(desc(HumanReview.created_at))

    if profile.role == "officer":
        officer = await get_officer_profile(db, profile.id)
        if officer is None or officer.department_id is None:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})

        dept_grievances_result = await db.execute(
            select(Grievance).where(Grievance.current_department_id == officer.department_id)
        )
        dept_grievances = list(dept_grievances_result.scalars().all())
        allowed_grievance_ids = {
            g.id
            for g in dept_grievances
            if not g.sensitive or officer.can_review_sensitive
        }
        if not allowed_grievance_ids:
            return envelope(data={"items": [], "next_cursor": None, "has_more": False})

        query = query.where(HumanReview.grievance_id.in_(allowed_grievance_ids))
        if not officer.can_review_sensitive:
            query = query.where(HumanReview.review_type != "SENSITIVE_REVIEW")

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
                    "review_id": str(r.id),
                    "grievance_id": str(r.grievance_id),
                    "review_type": r.review_type,
                    "status": r.status,
                    "reason": r.reason,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ],
            "next_cursor": rows[-1].created_at.isoformat() if rows and has_more else None,
            "has_more": has_more,
        }
    )


@router.post("/{review_id}/decision")
async def review_decision(
    review_id: UUID,
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Approve/modify/request-info on a review (authorised reviewers only)."""
    from sqlalchemy import select

    decision = body.get("decision")
    if decision not in ("APPROVED", "MODIFIED", "INFO_REQUESTED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_decision",
        )

    review_result = await db.execute(
        select(HumanReview).where(HumanReview.id == review_id)
    )
    existing_review = review_result.scalar_one_or_none()
    if existing_review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="review_not_found",
        )

    grievance = await get_grievance_by_id(db, existing_review.grievance_id)
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="grievance_not_found",
        )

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
        is_sensitive = bool(
            grievance.sensitive or existing_review.review_type == "SENSITIVE_REVIEW"
        )
        if is_sensitive and not officer.can_review_sensitive:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="sensitive_review_permission_required",
            )

    review = await decide_review(
        db,
        review_id=review_id,
        decision=decision,
        reviewer_id=profile.id,
        decision_notes=body.get("notes"),
    )
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="review_not_found",
        )
    await db.commit()
    return envelope(
        data={
            "review_id": str(review.id),
            "decision": review.status,
            "reviewer_id": str(review.reviewer_profile_id) if review.reviewer_profile_id else None,
        }
    )


@router.post("")
async def create_review(
    body: dict,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a human review request for a grievance (officer/admin scoped)."""
    raw_grievance_id = body.get("grievance_id")
    review_type = body.get("review_type", "SENSITIVE_REVIEW")
    reason = body.get("reason", "Policy requires human review")
    if not raw_grievance_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id_required",
        )
    try:
        grievance_id = UUID(str(raw_grievance_id))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_grievance_id",
        )

    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="grievance_not_found",
        )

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

    review = await create_review_request(
        db,
        grievance_id=grievance_id,
        review_type=review_type,
        reason=reason,
        requested_by_type="USER",
        requested_by_id=profile.id,
    )
    await db.commit()
    return envelope(
        data={
            "review_id": str(review.id),
            "status": review.status,
            "reason": review.reason,
        }
    )
