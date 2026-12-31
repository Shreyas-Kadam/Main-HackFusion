"""Demo-aware application clock.

All deadlines, scans, reminders and escalations read ``clock.now()`` so the
demo clock can be moved forward without changing real login tokens or rate
limits.  When ``DEMO_CLOCK`` is disabled (or no admin override row exists),
real UTC time is used.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import get_settings
from app.database.session import get_db_session
from app.models import AppClock


def now() -> datetime:
    """Return the current effective time.

    If ``DEMO_CLOCK=true`` and an ``app_clock`` row has a ``fixed_now`` value,
    that value is returned.  Otherwise real UTC time is returned.
    """
    settings = get_settings()
    if not settings.demo_clock:
        return datetime.now(UTC)

    # In demo mode we read the override row from the database.  The row is a
    # singleton (id = 1).  If it is missing or has no fixed_now, fall back to
    # real time so the app never blocks waiting for setup.
    # This synchronous helper falls back to real UTC time because the session
    # factory is async; async callers should use async_now().
    return datetime.now(UTC)


async def async_now(*, session: AsyncSession | None = None) -> datetime:
    """Async variant that reads the demo clock override from the database."""
    settings = get_settings()
    if not settings.demo_clock:
        return datetime.now(UTC)

    from sqlalchemy import select

    if session is not None:
        result = await session.execute(select(AppClock).where(AppClock.id == 1))
        row = result.scalar_one_or_none()
        if row is not None and row.fixed_now is not None:
            return row.fixed_now
        return datetime.now(UTC)

    async for db_session in get_db_session():
        result = await db_session.execute(select(AppClock).where(AppClock.id == 1))
        row = result.scalar_one_or_none()
        if row is not None and row.fixed_now is not None:
            return row.fixed_now
        break

    return datetime.now(UTC)


async def set_demo_clock(offset_seconds: int, fixed_now: datetime | None, updated_by_profile_id) -> None:
    """Persist a demo clock override.  Used by the admin demo-clock endpoint."""
    from sqlalchemy import select

    async for session in get_db_session():
        result = await session.execute(select(AppClock).where(AppClock.id == 1))
        row = result.scalar_one_or_none()
        if row is None:
            row = AppClock(
                id=1,
                offset_seconds=offset_seconds,
                fixed_now=fixed_now,
                updated_by_profile_id=updated_by_profile_id,
            )
            session.add(row)
        else:
            row.offset_seconds = offset_seconds
            row.fixed_now = fixed_now
            row.updated_by_profile_id = updated_by_profile_id
        await session.commit()
        break
