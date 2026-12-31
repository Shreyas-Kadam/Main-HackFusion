"""Human review domain service."""

from __future__ import annotations

from datetime import UTC
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review import HumanReview
from app.repositories.grievance import get_grievance_by_id
from app.repositories.review import create_human_review
from app.repositories.user import get_citizen_profile
from app.services.audit import write_audit
from app.services.notification import create_notification


async def create_review_request(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    review_type: str,
    reason: str,
    requested_by_type: str = "AI_SYSTEM",
    requested_by_id: UUID | None = None,
) -> HumanReview:
    """Create a human review request and persist it before graph pause."""
    review = await create_human_review(
        session,
        grievance_id=grievance_id,
        review_type=review_type,
        reason=reason,
        requested_by_type=requested_by_type,
    )
    await session.flush()

    # Audit the review request
    await write_audit(
        session,
        actor_type=requested_by_type,
        actor_id=str(requested_by_id) if requested_by_id else None,
        action="create_human_review",
        entity_type="grievance",
        entity_id=str(grievance_id),
        reason=reason,
        policy_rule=review_type,
    )
    await session.flush()
    return review


async def decide_review(
    session: AsyncSession,
    *,
    review_id: UUID,
    decision: str,  # APPROVED, MODIFIED, INFO_REQUESTED
    reviewer_id: UUID,
    decision_notes: str | None = None,
) -> HumanReview | None:
    """Record an authorised reviewer's decision on a review."""
    from sqlalchemy import select

    result = await session.execute(
        select(HumanReview).where(HumanReview.id == review_id)
    )
    review = result.scalar_one_or_none()
    if review is None:
        return None

    from datetime import datetime

    review.status = decision
    review.reviewer_profile_id = reviewer_id
    review.decision_notes = decision_notes
    review.decided_at = datetime.now(UTC)
    session.add(review)
    await session.flush()

    # Audit the decision
    await write_audit(
        session,
        actor_type="USER",
        actor_id=str(reviewer_id),
        action=f"review_{decision.lower()}",
        entity_type="human_review",
        entity_id=str(review_id),
        reason=decision_notes or f"Review {decision}",
    )

    if decision == "INFO_REQUESTED":
        grievance = await get_grievance_by_id(session, review.grievance_id)
        if grievance is not None:
            citizen = await get_citizen_profile(session, grievance.citizen_id)
            recipient_profile_id = (
                citizen.profile_id if citizen is not None else grievance.citizen_id
            )
            body = "An officer has requested additional information on your grievance."
            if not grievance.sensitive and decision_notes:
                body = f"{body} Note: {decision_notes}"
            await create_notification(
                session,
                recipient_profile_id=recipient_profile_id,
                grievance_id=grievance.id,
                event_type="INFO_REQUESTED",
                title=f"Information requested for {grievance.tracking_no}",
                body=body,
                payload={
                    "review_id": str(review.id),
                    "tracking_no": grievance.tracking_no,
                },
            )

    await session.flush()
    return review
