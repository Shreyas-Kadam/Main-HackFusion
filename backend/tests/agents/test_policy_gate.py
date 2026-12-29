"""Tests for the policy gate agent.

Blueprint 5.1 & 2.2:
- Unknown category ID rejected by deterministic code.
- Category Master controls department and SLA.
- Sensitive category always enters restricted route.
- Sensitivity one-way ratchet: model cannot downgrade sensitivity.
- Low confidence routes to human review.
"""

from app.agents.rule_based.policy import gate, CONFIDENCE_THRESHOLD


def test_unknown_category_routes_to_human_review():
    result = gate(
        category_id=None,
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=False,
        model_sensitive_signal=False,
        identity_hiding=False,
    )
    assert result["route"] == "HUMAN_REVIEW"
    assert result["review_required"] is True
    assert result["allowed_actions"] == []


def test_sensitive_category_restricted_route():
    result = gate(
        category_id="SENS001",
        taluka="Nanded",
        sensitive=True,
        keyword_sensitive=False,
        model_sensitive_signal=False,
        identity_hiding=False,
    )
    assert result["route"] == "SENSITIVE_REVIEW"
    assert result["sensitive"] is True
    assert result["review_required"] is True


def test_keyword_sensitive_triggers_restricted_route():
    result = gate(
        category_id="ROAD001",
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=True,
        model_sensitive_signal=False,
        identity_hiding=False,
    )
    assert result["route"] == "SENSITIVE_REVIEW"
    assert result["sensitive"] is True


def test_model_signal_triggers_restricted_route():
    result = gate(
        category_id="ROAD001",
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=False,
        model_sensitive_signal=True,
        identity_hiding=False,
    )
    assert result["route"] == "SENSITIVE_REVIEW"
    assert result["sensitive"] is True


def test_sensitivity_one_way_ratchet_model_cannot_downgrade():
    # Even if model says not sensitive, keyword signal wins
    result = gate(
        category_id="ROAD001",
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=True,
        model_sensitive_signal=False,
        identity_hiding=False,
    )
    assert result["sensitive"] is True
    assert result["route"] == "SENSITIVE_REVIEW"


def test_low_confidence_routes_to_human_review():
    result = gate(
        category_id="ROAD001",
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=False,
        model_sensitive_signal=False,
        identity_hiding=False,
        confidence=0.5,  # below 0.75 threshold
    )
    assert result["route"] == "HUMAN_REVIEW"
    assert result["review_required"] is True


def test_high_confidence_auto_assign():
    result = gate(
        category_id="ROAD001",
        taluka="Nanded",
        sensitive=False,
        keyword_sensitive=False,
        model_sensitive_signal=False,
        identity_hiding=False,
        confidence=0.9,
    )
    assert result["route"] == "AUTO_ASSIGN"
    assert result["review_required"] is False


def test_confidence_threshold_value():
    # Threshold is 0.75 per Blueprint
    assert CONFIDENCE_THRESHOLD == 0.75
