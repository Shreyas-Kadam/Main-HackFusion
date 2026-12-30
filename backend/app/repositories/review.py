"""Review repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review import HumanReview


async def get_human_review(
    session: AsyncSession,
    grievance_id: UUID,
) -> HumanReview | None:
    result = await session.execute(
        select(HumanReview).where(HumanReview.grievance_id == grievance_id)
    )
    return result.scalar_one_or_none()


async def create_human_review(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    review_type: str,
    reason: str,
    requested_by_type: str = "AI_SYSTEM",
) -> HumanReview:
    review = HumanReview(
        grievance_id=grievance_id,
        review_type=review_type,
        status="PENDING",
        reason=reason,
        requested_by_type=requested_by_type,
    )
    session.add(review)
    await session.flush()
    return review
