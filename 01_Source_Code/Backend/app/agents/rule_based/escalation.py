"""Rule-based escalation agent.

Duty officer -> supervisor -> senior officer ladder.  Each trigger counted
once via unique trigger keys.  Senior officer miss = flagged for human
intervention, stops climbing.
"""

from __future__ import annotations


async def advance_escalation_level(
    *,
    grievance_id: str,
    current_level: int,
    trigger_key: str,
    escalation_hours: list[int] | None = None,
) -> dict:
    """Advance the escalation level by one step.

    Returns {new_level, owner_role, deadline_hours, trigger_key, reason}
    """
    hours = escalation_hours or [24, 12]
    new_level = min(current_level + 1, 3)
    level_names = {1: "duty", 2: "supervisor", 3: "senior"}

    return {
        "new_level": new_level,
        "owner_role": level_names.get(new_level, "senior"),
        "deadline_hours": hours[new_level - 2] if new_level >= 2 else hours[0],
        "trigger_key": trigger_key,
        "reason": f"escalated from level {current_level} to {new_level}",
    }
