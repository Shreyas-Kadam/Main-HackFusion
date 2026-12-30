"""Policy repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.policy import PolicyVersion


async def get_active_policy_version(
    session: AsyncSession,
) -> PolicyVersion | None:
    result = await session.execute(
        select(PolicyVersion).where(PolicyVersion.status == "active").order_by(PolicyVersion.created_at.desc())
    )
    return result.scalar_one_or_none()
