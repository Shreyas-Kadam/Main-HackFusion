"""Tests for effective() policy decision (Phase 0 stub).

Real implementation (H9) loads Category Master + local rules from DB.
These tests validate the stub returns sensible defaults.
"""

from app.policy.rules import effective, PolicyDecision


def test_effective_returns_policy_decision():
    decision = effective("ROAD001", "Nanded", "V1")
    assert isinstance(decision, PolicyDecision)
    assert decision.category_id == "ROAD001"
    assert decision.taluka == "Nanded"
    assert decision.route == "AUTO_ASSIGN"
    assert decision.sla_days == 5
    assert decision.sensitive is False


def test_effective_has_allowed_actions():
    decision = effective("ROAD001", "Nanded", "V1")
    assert "acknowledge_grievance" in decision.allowed_actions
    assert "assign_department" in decision.allowed_actions
