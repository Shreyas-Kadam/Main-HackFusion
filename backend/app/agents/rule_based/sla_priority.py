"""Priority and SLA risk agent — Phase 1.

Rule-based agent with 0 model calls. Uses category SLA, age, priority default,
severity and urgency hints, affected-population band, historical durations
and status. Returns priority, due date, risk band, explanation, rule version.

Rules (Blueprint 5.1):
  - A case past its due date is BREACHED.
  - Complaint count is not severity.
  - Escalation ladder defined in Extension 7.

Owned by Shubham.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone, timedelta


def calculate(
    category_sla_days: int,
    submitted_at: Optional[str] = None,
    severity_hint: Optional[str] = None,
    urgency_hint: Optional[str] = None,
    affected_population_band: Optional[str] = None,
    current_status: str = "SUBMITTED",
    historical_avg_duration_days: Optional[float] = None,
    demo_now: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculate priority and SLA risk for a grievance.

    Returns:
        {
            "priority": "P1" | "P2" | "P3" | "P4",
            "priority_score": int,
            "risk_band": "LOW" | "MEDIUM" | "HIGH" | "BREACHED",
            "sla_days": int,
            "due_at": ISO str or None,
            "breach_risk": float (0.0-1.0),
            "explanation": str,
            "rule_version": str,
        }
    """
    warnings: List[str] = []

    now = demo_now or datetime.now(timezone.utc).isoformat()
    now_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))

    # Parse submission date
    submitted_dt: Optional[datetime] = None
    if submitted_at:
        try:
            submitted_dt = datetime.fromisoformat(submitted_at.replace("Z", "+00:00"))
        except ValueError:
            warnings.append(f"Could not parse submitted_at: {submitted_at}")

    sla_days = category_sla_days or 5

    # Compute due date
    due_at = None
    if submitted_dt:
        due_at = (submitted_dt + timedelta(days=sla_days)).isoformat()

    # Age in days
    age_days = 0.0
    if submitted_dt:
        age_days = (now_dt - submitted_dt).total_seconds() / 86400.0

    # Base priority from severity/urgency hints
    severity_score = _severity_score(severity_hint)
    urgency_score = _urgency_score(urgency_hint)
    population_score = _population_score(affected_population_band)

    # Priority score: 0-100, weighted
    priority_score = int(
        severity_score * 0.4
        + urgency_score * 0.4
        + population_score * 0.2
    )
    # Floor by age (older cases get higher risk but not higher severity)
    age_boost = min(age_days / 30.0, 1.0) * 10  # max +10 for age
    priority_score = min(100, priority_score + int(age_boost))

    # Map to P1-P4
    if priority_score >= 80:
        priority = "P1"
    elif priority_score >= 60:
        priority = "P2"
    elif priority_score >= 40:
        priority = "P3"
    else:
        priority = "P4"

    # Breach risk
    breach_risk = 0.0
    if due_at:
        due_dt = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
        time_remaining = (due_dt - now_dt).total_seconds() / 86400.0
        if time_remaining <= 0:
            breach_risk = 1.0
        elif time_remaining <= 1:
            breach_risk = 0.9
        elif time_remaining <= 3:
            breach_risk = 0.6
        elif time_remaining <= 7:
            breach_risk = 0.3

    # Risk band
    if breach_risk >= 1.0 or (due_at and now_dt > datetime.fromisoformat(due_at.replace("Z", "+00:00"))):
        risk_band = "BREACHED"
    elif breach_risk >= 0.6:
        risk_band = "HIGH"
    elif breach_risk >= 0.3:
        risk_band = "MEDIUM"
    else:
        risk_band = "LOW"

    explanation = (
        f"Priority {priority} (score {priority_score}/100) based on "
        f"severity={severity_hint}, urgency={urgency_hint}, "
        f"population={affected_population_band}, age={age_days:.1f} days. "
        f"SLA: {sla_days} days, risk band={risk_band}. "
        "Priority is not based only on complaint count."
    )

    return {
        "priority": priority,
        "priority_score": priority_score,
        "risk_band": risk_band,
        "sla_days": sla_days,
        "due_at": due_at,
        "breach_risk": breach_risk,
        "explanation": explanation,
        "rule_version": "sla_priority_v1",
        "warnings": warnings,
    }


def _severity_score(hint: Optional[str]) -> int:
    if not hint:
        return 50
    h = hint.lower()
    if any(w in h for w in ("critical", "life", "danger", "flood", "fire", "collapsed")):
        return 90
    if any(w in h for w in ("major", "serious", "blocked", "no water", "no electricity")):
        return 70
    if any(w in h for w in ("moderate", "partial", "delayed")):
        return 50
    return 30


def _urgency_score(hint: Optional[str]) -> int:
    if not hint:
        return 50
    h = hint.lower()
    if any(w in h for w in ("immediate", "urgent", "now", "emergency")):
        return 90
    if any(w in h for w in ("soon", "this week", "quickly")):
        return 70
    return 40


def _population_score(band: Optional[str]) -> int:
    if not band:
        return 50
    b = band.lower()
    if any(w in b for w in ("city", "metro", "dense", "large")):
        return 70
    if any(w in b for w in ("town", "medium")):
        return 50
    if any(w in b for w in ("village", "rural", "small")):
        return 30
    return 50
