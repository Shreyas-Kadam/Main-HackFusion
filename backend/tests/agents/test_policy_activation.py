"""Tests for Extension 1 — Live policy activation (Blueprint 27.1)
and Extension 7 — Escalation ladder (Blueprint 27.7).

Tests:
  - V1 → V2 → bad V3 (rejected) → valid V3 → V4 → V4 again (idempotent)
  - Bad V3 files report file/line/reason
  - Activating identical content → already_active, no work order
  - Department change → work order + stop notice
  - Escalation ladder: duty → supervisor → senior, trigger-once, human intervention
"""

import pytest
from app.policy.activation import (
    PolicyVersionManager,
    PolicyActivationResult,
    PolicyValidationError,
    EscalationManager,
    EscalationStep,
    advance_level,
)


@pytest.fixture
def manager():
    """Fresh policy manager per test."""
    return PolicyVersionManager()


# ---- Valid policy file contents (minimal) ----

V1_FILES = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D001,5\n",
    "fields.csv": "category_id,field_name,field_type\nROAD001,landmark,text\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\n",
    "policy_metadata.json": '{"version": "V1", "description": "Initial"}',
}

V2_FILES = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,4\n",
    "fields.csv": "category_id,field_name,field_type\nROAD001,landmark,text\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,4\n",
    "policy_metadata.json": '{"version": "V2", "description": "Road inspection cell"}',
}

V3_FILES = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,2\n",
    "fields.csv": "category_id,field_name,field_type\nROAD001,landmark,text\nROAD001,access_blocked,text\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,2\n",
    "policy_metadata.json": '{"version": "V3", "description": "Before/after photos"}',
}

V4_FILES = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,3\n",
    "fields.csv": "category_id,field_name,field_type\nROAD001,landmark,text\nROAD001,access_blocked,text\nROAD001,days_seen,number\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\nROAD001,Nanded,D021,3\n",
    "policy_metadata.json": '{"version": "V4", "description": "Shorter SLA"}',
}


# ---- Bad V3 files (Blueprint 27.1) ----

BAD_DUPLICATE_ID = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\n"
    + "\n".join(
        [f"C{i:03d},Nanded,D001,5" for i in range(1, 51)]
        + ["C001,Nanded,D001,5"]  # line 52: C001 appears twice
    ),
    "fields.csv": "category_id,field_name,field_type\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\n",
    "policy_metadata.json": '{"version": "V3_bad"}',
}

BAD_UNKNOWN_DEPT = {
    "policy_cases.csv": "category_id,taluka,department_id,sla_days\n"
    + "\n".join(
        [f"C{i:03d},Nanded,D001,5" for i in range(1, 8)]
        + ["C008,Nanded,D999,5"]  # line 9: D999 unknown
    ),
    "fields.csv": "category_id,field_name,field_type\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\n",
    "policy_metadata.json": '{"version": "V3_bad"}',
}

BAD_UNKNOWN_FIELD = {
    "policy_cases.csv": "C001,Nanded,D001,5\n",
    "fields.csv": "category_id,field_name,field_type\nC007,floor_number\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\n",
    "policy_metadata.json": '{"version": "V3_bad"}',
}

BAD_UNSAFE_CLOSURE = {
    "policy_cases.csv": "C017,Nanded,D001,5\n",
    "fields.csv": "category_id,field_name,field_type\n",
    "local_rules.csv": "category_id,taluka,department_id,sla_days\n",
    "unsafe_closure.csv": "category_id,auto_resolution\nC017,true\n",
    "policy_metadata.json": '{"version": "V3_bad"}',
}


class TestPolicyActivationHappyPath:
    def test_v1_activates_successfully(self, manager):
        result = manager.activate_policy_version("V1", V1_FILES, activated_by="shubham")
        assert result.activated is True
        assert result.rejected is False
        assert result.already_active is False
        assert result.activated_at is not None

        active = manager.get_active_version()
        assert active is not None
        assert active.version == "V1"
        assert active.status == "active"

    def test_v2_after_v1_changes_department(self, manager):
        manager.activate_policy_version("V1", V1_FILES, activated_by="shubham")
        result = manager.activate_policy_version("V2", V2_FILES, activated_by="shubham")
        assert result.activated is True
        assert result.work_orders_created == 1  # new dept gets work order
        assert result.stopped_work_orders == 1  # old dept gets stop notice

    def test_v4_after_v3(self, manager):
        manager.activate_policy_version("V1", V1_FILES)
        manager.activate_policy_version("V2", V2_FILES)
        manager.activate_policy_version("V3", V3_FILES)
        result = manager.activate_policy_version("V4", V4_FILES)
        assert result.activated is True
        assert manager.get_active_version().version == "V4"


class TestIdempotentReactivation:
    def test_activating_same_version_twice_is_noop(self, manager):
        result1 = manager.activate_policy_version("V1", V1_FILES)
        assert result1.activated is True

        result2 = manager.activate_policy_version("V1", V1_FILES)
        assert result2.activated is False
        assert result2.already_active is True
        assert result2.work_orders_created == 0
        assert result2.rejected is False

        # Active version unchanged
        assert manager.get_active_version().version == "V1"

    def test_different_content_new_version_activates(self, manager):
        manager.activate_policy_version("V1", V1_FILES)
        result = manager.activate_policy_version("V2", V2_FILES)
        assert result.activated is True
        assert result.already_active is False


class TestBadV3Rejections:
    def test_duplicate_id_csv_rejected(self, manager):
        result = manager.activate_policy_version("V3_bad", BAD_DUPLICATE_ID)
        assert result.rejected is True
        assert result.activated is False
        assert len(result.errors) == 1
        assert result.errors[0].file == "policy_cases.csv"
        assert result.errors[0].line == 52
        assert "appears twice" in result.errors[0].reason

    def test_unknown_department_csv_rejected(self, manager):
        result = manager.activate_policy_version("V3_bad", BAD_UNKNOWN_DEPT)
        assert result.rejected is True
        assert result.activated is False
        assert len(result.errors) == 1
        assert result.errors[0].file == "policy_cases.csv"
        assert result.errors[0].line == 9
        assert "does not exist" in result.errors[0].reason

    def test_unknown_field_csv_rejected(self, manager):
        result = manager.activate_policy_version("V3_bad", BAD_UNKNOWN_FIELD)
        assert result.rejected is True
        assert result.activated is False
        assert len(result.errors) == 1
        assert result.errors[0].file == "fields.csv"
        assert result.errors[0].line == 2
        assert "not in fields.csv" in result.errors[0].reason

    def test_unsafe_closure_csv_rejected(self, manager):
        result = manager.activate_policy_version("V3_bad", BAD_UNSAFE_CLOSURE)
        assert result.rejected is True
        assert len(result.errors) == 1
        assert result.errors[0].file == "unsafe_closure.csv"
        assert result.errors[0].line == 2
        assert "auto-resolution" in result.errors[0].reason


class TestRejectedVersionStaysRejected:
    def test_rejected_version_does_not_become_active(self, manager):
        manager.activate_policy_version("V1", V1_FILES)
        result = manager.activate_policy_version("V3_bad", BAD_DUPLICATE_ID)
        assert result.rejected is True

        active = manager.get_active_version()
        assert active is not None
        assert active.version == "V1"  # V1 still active

        # V3_bad record exists as rejected
        v3 = manager.get_version("V3_bad")
        assert v3 is not None
        assert v3.status == "rejected"


class TestActivationOrder:
    def test_v1_to_v4_demo_sequence(self, manager):
        """Blueprint 27.1 demo: V1 → V2 → bad V3 (rejected) → V3 → V4 → V4 again."""
        # V1
        r1 = manager.activate_policy_version("V1", V1_FILES)
        assert r1.activated is True

        # V2
        r2 = manager.activate_policy_version("V2", V2_FILES)
        assert r2.activated is True

        # Bad V3 rejected
        r_bad = manager.activate_policy_version("V3_bad", BAD_DUPLICATE_ID)
        assert r_bad.rejected is True

        # Valid V3
        r3 = manager.activate_policy_version("V3", V3_FILES)
        assert r3.activated is True
        assert manager.get_active_version().version == "V3"

        # V4
        r4 = manager.activate_policy_version("V4", V4_FILES)
        assert r4.activated is True
        assert manager.get_active_version().version == "V4"

        # V4 again → already active, no-op
        r4_again = manager.activate_policy_version("V4", V4_FILES)
        assert r4_again.already_active is True
        assert r4_again.activated is False
        assert r4_again.work_orders_created == 0


# ---------------------------------------------------------------------------
# Extension 7 — Escalation ladder tests
# ---------------------------------------------------------------------------


class TestEscalationLadder:
    def _fresh_manager(self):
        return EscalationManager()

    def test_duty_to_supervisor(self):
        m = self._fresh_manager()
        step = m.advance_level("gr-1", "DISPUTE:1", current_level="duty")
        assert step.from_level == "duty"
        assert step.to_level == "supervisor"
        assert step.escalation_hours == 24  # default for supervisor level
        assert step.human_intervention is False

    def test_supervisor_to_senior(self):
        m = self._fresh_manager()
        step = m.advance_level("gr-2", "DISPUTE:1", current_level="supervisor")
        assert step.from_level == "supervisor"
        assert step.to_level == "senior"
        assert step.escalation_hours == 12  # default for senior level

    def test_trigger_once_not_duplicated(self):
        m = self._fresh_manager()
        step1 = m.advance_level("gr-3", "MISS:L1", current_level="duty")
        step2 = m.advance_level("gr-3", "MISS:L1", current_level="duty")
        # Same trigger key → same step returned, not duplicated
        assert step1.trigger_key == step2.trigger_key
        assert step1.to_level == step2.to_level
        steps = m.get_steps("gr-3")
        assert len(steps) == 1  # only one step for this trigger

    def test_different_triggers_escalate(self):
        m = self._fresh_manager()
        s1 = m.advance_level("gr-4", "DISPUTE:1", current_level="duty")
        s2 = m.advance_level("gr-4", "MISS:L1", current_level="supervisor")
        assert s1.to_level == "supervisor"
        assert s2.to_level == "senior"

    def test_senior_miss_triggers_human_intervention(self):
        m = self._fresh_manager()
        step = m.advance_level("gr-5", "MISS:L2", current_level="senior")
        assert step.to_level == "senior"
        assert step.human_intervention is True
        assert step.escalation_hours == 0

    def test_advance_level_module_wrapper(self):
        step = advance_level("gr-x", "DISPUTE:1", current_level="duty")
        assert isinstance(step, EscalationStep)
        assert step.to_level == "supervisor"
