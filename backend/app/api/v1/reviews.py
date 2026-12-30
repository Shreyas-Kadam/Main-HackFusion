"""Human review queue API routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db
from app.models.user import Profile
from app.schemas.common import envelope
from app.services.review import create_review_request, decide_review

router = APIRouter(tags=["reviews"])


@router.get("")
async def list_reviews(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List pending human review requests."""
    from sqlalchemy import desc, select

    from app.models.review import HumanReview

    query = select(HumanReview).order_by(desc(HumanReview.created_at))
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
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Approve/modify/request-info on a review."""
    decision = body.get("decision")
    if decision not in ("APPROVED", "MODIFIED", "INFO_REQUESTED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid_decision",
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
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a human review request for a grievance."""
    grievance_id = body.get("grievance_id")
    review_type = body.get("review_type", "SENSITIVE_REVIEW")
    reason = body.get("reason", "Policy requires human review")
    if not grievance_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id_required",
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
