"""Migration 0002: extension tables for the seven required extensions.

Created by Akash based on drafts from each extension lead (Phase 0).
Tables:
- policy_versions, local_rules, policy_fields, policy_evaluations  (Ext 1 - Shubham)
- grievance_tasks, task_dependencies, task_transfers              (Ext 3 - Akash)
- grievance_deadlines, escalation_triggers                         (Ext 7 - Shubham)
- repair_evidence                                                  (Ext 4 - Deepesh)
- recurrence_findings                                              (Ext 6 - Deepesh)
- reminders                                                        (Ext 5 - Akash/Shreyas)
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_extension_schema"
down_revision: str | Sequence[str] | None = "0001_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all extension tables."""

    # --- Extension 1: Live policy ---
    op.create_table(
        "policy_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_label", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="draft", nullable=False),
        sa.Column("errors", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_by_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["activated_by_profile_id"], ["profiles.id"], name="fk_policy_versions_activated_by_profiles", ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_policy_versions"),
        sa.UniqueConstraint("version_label", name="uq_policy_versions_label"),
    )

    op.create_table(
        "local_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("policy_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Text(), nullable=False),
        sa.Column("taluka", sa.Text(), nullable=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sla_days", sa.Integer(), nullable=True),
        sa.Column("review_required", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("evidence_mode", sa.Text(), server_default="none", nullable=False),
        sa.Column("escalation_hours", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], name="fk_local_rules_policy_version", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["grievance_categories.id"], name="fk_local_rules_category", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_local_rules_department", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_local_rules"),
    )

    op.create_table(
        "policy_fields",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("policy_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Text(), nullable=False),
        sa.Column("field_name", sa.Text(), nullable=False),
        sa.Column("field_type", sa.Text(), server_default="text", nullable=False),
        sa.Column("required", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], name="fk_policy_fields_policy_version", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["grievance_categories.id"], name="fk_policy_fields_category", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_policy_fields"),
    )

    op.create_table(
        "policy_evaluations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("policy_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("effective_route", sa.Text(), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sla_days", sa.Integer(), nullable=True),
        sa.Column("sensitive", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_policy_evaluations_grievance", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["policy_version_id"], ["policy_versions.id"], name="fk_policy_evaluations_policy_version", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_policy_evaluations"),
    )

    # --- Extension 3: Linked tasks ---
    op.create_table(
        "grievance_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.Text(), server_default="WAITING", nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('WAITING', 'READY', 'IN_PROGRESS', 'DONE', 'CANCELLED')",
            name="task_status_valid",
        ),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_tasks_grievance", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], name="fk_tasks_department", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_officer_id"], ["officer_profiles.id"], name="fk_tasks_officer", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_grievance_tasks"),
    )

    op.create_table(
        "task_dependencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("depends_on_task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["grievance_tasks.id"], name="fk_task_deps_task", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["depends_on_task_id"], ["grievance_tasks.id"], name="fk_task_deps_depends_on", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_task_dependencies"),
        sa.UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependencies"),
    )

    op.create_table(
        "task_transfers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("transfer_reason", sa.Text(), nullable=True),
        sa.Column("progress_since_last_transfer", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("locked", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("locked_by_senior_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["grievance_tasks.id"], name="fk_task_transfers_task", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_department_id"], ["departments.id"], name="fk_task_transfers_from_dept", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["to_department_id"], ["departments.id"], name="fk_task_transfers_to_dept", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["locked_by_senior_officer_id"], ["officer_profiles.id"], name="fk_task_transfers_locked_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_task_transfers"),
    )

    # --- Extension 7: Deadlines and escalation triggers ---
    op.create_table(
        "grievance_deadlines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("deadline_type", sa.Text(), nullable=False),  # SLA, ESCALATION_L1, ESCALATION_L2, ESCALATION_L3
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("met", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("missed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_deadlines_grievance", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_grievance_deadlines"),
    )

    op.create_table(
        "escalation_triggers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("trigger_key", sa.Text(), nullable=False),  # e.g. DISPUTE:1, MISS:L1
        sa.Column("escalation_level", sa.Integer(), nullable=False),
        sa.Column("triggered_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("counted", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_triggers_grievance", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_escalation_triggers"),
        sa.UniqueConstraint("trigger_key", name="uq_escalation_triggers_trigger_key"),
    )

    # --- Extension 4: Repair evidence ---
    op.create_table(
        "repair_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("photo_before_url", sa.Text(), nullable=True),
        sa.Column("photo_after_url", sa.Text(), nullable=True),
        sa.Column("fingerprint_before", sa.Text(), nullable=True),
        sa.Column("fingerprint_after", sa.Text(), nullable=True),
        sa.Column("location_before", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("location_after", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("time_before", sa.DateTime(timezone=True), nullable=True),
        sa.Column("time_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verdict", sa.Text(), server_default="PENDING", nullable=False),
        sa.Column("reasons", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("checked_by_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "verdict IN ('PLAUSIBLE', 'NEEDS_MORE_EVIDENCE', 'SUSPICIOUS')",
            name="repair_evidence_verdict_valid",
        ),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_repair_evidence_grievance", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["checked_by_profile_id"], ["profiles.id"], name="fk_repair_evidence_checked_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_repair_evidence"),
    )

    # --- Extension 6: Recurrence findings ---
    op.create_table(
        "recurrence_findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("taluka", sa.Text(), nullable=False),
        sa.Column("locality", sa.Text(), nullable=False),
        sa.Column("episode_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("first_episode_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_repair_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("related_category_ids", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("finding", sa.Text(), server_default="none", nullable=False),
        sa.Column("proposed_inspection", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("officer_decision", sa.Text(), server_default="pending", nullable=False),
        sa.Column("decided_by_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "finding IN ('none', 'suspected', 'confirmed')",
            name="recurrence_finding_valid",
        ),
        sa.CheckConstraint(
            "officer_decision IN ('pending', 'approved', 'dismissed')",
            name="recurrence_decision_valid",
        ),
        sa.ForeignKeyConstraint(["decided_by_profile_id"], ["profiles.id"], name="fk_recurrence_decided_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_recurrence_findings"),
        sa.UniqueConstraint("taluka", "locality", name="uq_recurrence_taluka_locality"),
    )

    # --- Extension 5: Reminders ---
    op.create_table(
        "reminders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("intake_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reminder_type", sa.Text(), nullable=False),  # draft, answers, confirmation
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("channel", sa.Text(), server_default="in_app", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.id"], name="fk_reminders_grievance", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["intake_session_id"], ["intake_sessions.id"], name="fk_reminders_intake_session", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_reminders"),
    )


def downgrade() -> None:
    """Drop all extension tables in reverse dependency order."""
    op.drop_table("reminders")
    op.drop_table("recurrence_findings")
    op.drop_table("repair_evidence")
    op.drop_table("escalation_triggers")
    op.drop_table("grievance_deadlines")
    op.drop_table("task_transfers")
    op.drop_table("task_dependencies")
    op.drop_table("grievance_tasks")
    op.drop_table("policy_evaluations")
    op.drop_table("policy_fields")
    op.drop_table("local_rules")
    op.drop_table("policy_versions")
