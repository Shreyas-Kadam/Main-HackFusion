"""Tests for authorization.

Blueprint 3.4 & 12.2:
- Officer cannot grant themselves sensitive-review permission.
- Citizen cannot call admin endpoints.
- Tool rejects unauthorised role.
"""

import pytest

from app.policy.authorize import authorize, Actor, AuthorizationError, can_review_sensitive


def test_officer_can_assign_in_own_department():
    actor = Actor(user_id="off1", role="officer", department_id="D1")
    # Should not raise
    authorize(actor, "assign_department", "gr1")


def test_citizen_cannot_staff_action():
    actor = Actor(user_id="c1", role="citizen")
    with pytest.raises(AuthorizationError):
        authorize(actor, "assign_department", "gr1")


def test_officer_cannot_review_sensitive_without_permission():
    actor = Actor(user_id="off1", role="officer", can_review_sensitive=False)
    assert can_review_sensitive(actor) is False


def test_admin_can_review_sensitive():
    actor = Actor(user_id="ad1", role="admin")
    assert can_review_sensitive(actor) is True


def test_unknown_action_raises():
    actor = Actor(user_id="off1", role="officer")
    with pytest.raises(AuthorizationError):
        authorize(actor, "delete_database", "gr1")
