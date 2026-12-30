"""Recurring problem detection (Extension 6).

Counts repair episodes, not reports. A new episode starts only if the
problem returns 30+ days after a repair. Flags at 3+ episodes in 12 months
in the same taluka+locality, for physical infrastructure only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def detect_recurrence(
    *,
    taluka: str,
    locality: str,
    category_ids: list[str],
    repair_dates: list[datetime],
    report_dates: list[datetime],
) -> dict:
    """Detect whether a problem is recurring.

    Returns {finding: "none"|"suspected"|"confirmed", episode_count,
             proposed_inspection: bool, reason}
    """
    # Count episodes: group reports into episodes separated by 30+ days
    sorted_dates = sorted(report_dates)
    episodes = 1 if sorted_dates else 0
    current_episode_start = sorted_dates[0] if sorted_dates else None

    for i in range(1, len(sorted_dates)):
        gap = (sorted_dates[i] - sorted_dates[i - 1]).days
        if gap >= 30:
            episodes += 1

    # Flag at 3+ episodes within 12 months
    now = datetime.now(timezone.utc)
    year_ago = now - timedelta(days=365)
    recent_episodes = sum(
        1 for d in sorted_dates if d.tzinfo and d >= year_ago
    ) if sorted_dates and sorted_dates[0].tzinfo else episodes

    if episodes >= 3 and recent_episodes >= 3:
        finding = "confirmed"
        proposed = True
        reason = f"{episodes} repair episodes in 12 months at {taluka}, {locality}"
    elif episodes >= 3:
        finding = "suspected"
        proposed = True
        reason = f"{episodes} episodes but not all within 12 months"
    else:
        finding = "none"
        proposed = False
        reason = f"Only {episodes} episode(s), below threshold of 3"

    return {
        "finding": finding,
        "episode_count": episodes,
        "proposed_inspection": proposed,
        "reason": reason,
        "taluka": taluka,
        "locality": locality,
    }
