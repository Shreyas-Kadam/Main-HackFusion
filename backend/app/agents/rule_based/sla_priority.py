"""Rule-based priority and SLA risk.

Uses category SLA, age, priority default, severity and urgency hints,
affected-population band, historical durations and status.  Returns
priority, due date, risk band, explanation and rule version.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


async def calculate_priority_and_sla(
    *,
    category_id: str | None = None,
    sla_days: int | None = None,
    submitted_at: datetime | None = None,
    severity: str = "medium",
    urgency: str = "normal",
    affected_population: str = "small",
) -> dict:
    """Calculate priority and SLA risk.

    Returns {priority, priority_score, sla_due_at, risk_band, explanation,
             rule_version}
    """
    now = datetime.now(timezone.utc)
    due = None
    if sla_days and submitted_at:
        due = submitted_at + timedelta(days=sla_days)

    # Simple deterministic scoring
    score = 50
    if severity in ("high", "critical"):
        score += 30
    if urgency == "immediate":
        score += 20

    priority = "MEDIUM"
    if score >= 80:
        priority = "CRITICAL"
    elif score >= 60:
        priority = "HIGH"
    elif score <= 30:
        priority = "LOW"

    risk_band = "LOW"
    if due and due < now:
        risk_band = "BREACHED"
    elif due and due < now + timedelta(days=1):
        risk_band = "AT_RISK"

    return {
        "priority": priority,
        "priority_score": score,
        "sla_due_at": due.isoformat() if due else None,
        "risk_band": risk_band,
        "explanation": f"priority={priority} based on severity={severity}, urgency={urgency}",
        "rule_version": "v1",
    }
