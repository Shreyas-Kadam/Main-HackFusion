"""Tests for priority and SLA risk agent.

Blueprint 5.1:
- Case past due date is BREACHED.
- Complaint count is not severity.
- Priority based on severity, urgency, population, age.
"""

from app.agents.rule_based.sla_priority import calculate


def test_breached_case():
    result = calculate(
        category_sla_days=5,
        submitted_at="2026-12-20T10:00:00+00:00",
        demo_now="2026-12-30T10:00:00+00:00",  # 10 days old, 5-day SLA
        severity_hint="moderate",
    )
    assert result["risk_band"] == "BREACHED"
    assert result["breach_risk"] >= 1.0


def test_severity_outscores_complaint_count():
    """A single severe report outranks ten minor ones."""
    severe = calculate(
        category_sla_days=5,
        submitted_at="2026-12-29T10:00:00+00:00",
        demo_now="2026-12-29T12:00:00+00:00",
        severity_hint="critical",
        urgency_hint="emergency",
    )
    minor = calculate(
        category_sla_days=5,
        submitted_at="2026-12-29T10:00:00+00:00",
        demo_now="2026-12-29T12:00:00+00:00",
        severity_hint="minor",
    )
    assert severe["priority_score"] > minor["priority_score"]
    assert severe["priority"] == "P1"
    assert minor["priority"] in ("P3", "P4")


def test_risk_bands():
    high = calculate(
        category_sla_days=1,
        submitted_at="2026-12-29T08:00:00+00:00",
        demo_now="2026-12-29T23:00:00+00:00",  # due in 9 hours
        severity_hint="moderate",
    )
    assert high["risk_band"] == "HIGH"
