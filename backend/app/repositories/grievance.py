"""Grievance repository operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import Grievance


async def get_grievance_by_id(
    session: AsyncSession, grievance_id: UUID
) -> Grievance | None:
    result = await session.execute(
        select(Grievance).where(Grievance.id == grievance_id)
    )
    return result.scalar_one_or_none()


async def get_grievance_by_tracking_no(
    session: AsyncSession, tracking_no: str
) -> Grievance | None:
    result = await session.execute(
        select(Grievance).where(Grievance.tracking_no == tracking_no)
    )
    return result.scalar_one_or_none()


async def get_grievance_by_idempotency_key(
    session: AsyncSession, idempotency_key: str
) -> Grievance | None:
    result = await session.execute(
        select(Grievance).where(Grievance.idempotency_key == idempotency_key)
    )
    return result.scalar_one_or_none()


async def create_grievance(
    session: AsyncSession,
    *,
    tracking_no: str,
    citizen_id: UUID,
    category_id: str | None = None,
    original_text: str,
    normalized_text_en: str | None = None,
    original_language: str | None = None,
    taluka: str | None = None,
    locality: str | None = None,
    status: str = "SUBMITTED",
    workflow_state: str = "PENDING",
    idempotency_key: str | None = None,
    sensitive: bool = False,
    identity_hiding: bool = False,
) -> Grievance:
    grievance = Grievance(
        tracking_no=tracking_no,
        citizen_id=citizen_id,
        category_id=category_id,
        original_text=original_text,
        normalized_text_en=normalized_text_en,
        original_language=original_language,
        taluka=taluka,
        locality=locality,
        status=status,
        workflow_state=workflow_state,
        idempotency_key=idempotency_key,
        sensitive=sensitive,
        identity_hiding=identity_hiding,
    )
    session.add(grievance)
    await session.flush()
    return grievance


async def list_grievances_for_citizen(
    session: AsyncSession,
    citizen_id: UUID,
    *,
    limit: int = 20,
    cursor: str | None = None,
) -> tuple[list[Grievance], bool]:
    from sqlalchemy import desc

    query = select(Grievance).where(Grievance.citizen_id == citizen_id)
    query = query.order_by(desc(Grievance.submitted_at), desc(Grievance.id))
    if cursor is not None:
        # cursor is an ISO timestamp; simple pagination
        from datetime import datetime

        cursor_time = datetime.fromisoformat(cursor)
        query = query.where(Grievance.submitted_at < cursor_time)
    query = query.limit(limit + 1)
    result = await session.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return rows, has_more


async def list_grievances_for_department(
    session: AsyncSession,
    department_id: UUID,
    *,
    limit: int = 20,
    cursor: str | None = None,
    include_sensitive: bool = True,
) -> tuple[list[Grievance], bool]:
    from sqlalchemy import desc

    query = select(Grievance).where(Grievance.current_department_id == department_id)
    if not include_sensitive:
        query = query.where(Grievance.sensitive.is_(False))
    query = query.order_by(desc(Grievance.submitted_at), desc(Grievance.id))
    if cursor is not None:
        from datetime import datetime

        cursor_time = datetime.fromisoformat(cursor)
        query = query.where(Grievance.submitted_at < cursor_time)
    query = query.limit(limit + 1)
    result = await session.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return rows, has_more


async def update_grievance_status(
    session: AsyncSession,
    grievance: Grievance,
    *,
    new_status: str,
    actor_type: str,
    actor_id: UUID | None = None,
    note: str | None = None,
) -> Grievance:
    from app.models.grievance import GrievanceStatusHistory

    grievance.status = new_status
    session.add(grievance)
    await session.flush()

    history = GrievanceStatusHistory(
        grievance_id=grievance.id,
        from_status=None,
        to_status=new_status,
        actor_type=actor_type,
        actor_id=actor_id,
        note=note,
    )
    session.add(history)
    await session.flush()
    return grievance
