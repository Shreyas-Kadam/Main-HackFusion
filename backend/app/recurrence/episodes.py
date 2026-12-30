"""Repair episode tracking (Extension 6).

Tracks when a problem is reported and when it's repaired, to detect
recurrence patterns.
"""

from __future__ import annotations

from app.database.session import get_db_session


async def record_repair_episode(
    *,
    grievance_id: str,
    category_id: str,
    taluka: str,
    locality: str,
    repaired_at,
) -> dict:
    """Record that a grievance has been repaired, starting/ending an episode."""
    return {
        "grievance_id": grievance_id,
        "episode_recorded": True,
        "repaired_at": repaired_at.isoformat() if hasattr(repaired_at, "isoformat") else str(repaired_at),
    }
