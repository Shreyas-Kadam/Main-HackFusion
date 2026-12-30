"""SLA scheduler: scans for breached deadlines and triggers escalations."""

from __future__ import annotations

from app.core.clock import async_now
from app.database.session import get_db_session


async def run_sla_scan() -> dict:
    """Scan all open grievances for SLA breaches.

    Returns {scanned: int, escalated: int, skipped: int}
    """
    async for session in get_db_session():
        from sqlalchemy import select

        from app.models.grievance import Grievance

        now = await async_now()
        result = await session.execute(
            select(Grievance).where(
                Grievance.status.in_(
                    ["SUBMITTED", "IN_REVIEW", "ASSIGNED", "IN_PROGRESS"]
                ),
                Grievance.sla_due_at.is_not(None),
                Grievance.sla_due_at < now,
            )
        )
        breached = list(result.scalars().all())
        return {
            "scanned": len(breached),
            "escalated": 0,
            "skipped": 0,
            "message": "SLA scan stub - implement escalation creation",
        }
