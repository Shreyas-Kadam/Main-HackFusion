"""Optional LLM-based case summary (on demand, cached).

Generated only when an officer clicks, then cached.  Not used in the
critical path.
"""

from __future__ import annotations


async def generate_case_summary(
    *,
    grievance_id: str,
    force_refresh: bool = False,
) -> dict:
    """Generate or return a cached one-line case summary."""
    return {
        "grievance_id": grievance_id,
        "summary": "Case summary not yet implemented.",
        "cached": False,
    }
