"""Migration 0003: Phase 6 scheduler job runs and reminder idempotency key.

Adds:
- scheduled_job_runs table for durable background job tracking
- reminders.idempotency_key unique column for duplicate-free citizen reminders
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_phase6_scheduler_jobs"
down_revision: str | Sequence[str] | None = "0002_extension_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create scheduled_job_runs and add idempotency_key to reminders."""
    op.create_table(
        "scheduled_job_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_type", sa.Text(), nullable=False),
        sa.Column("execution_key", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="RUNNING", nullable=False),
        sa.Column("instance_id", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("scanned_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("processed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("skipped_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scheduled_job_runs"),
        sa.UniqueConstraint("execution_key", name="uq_scheduled_job_runs_execution_key"),
    )
    op.create_index(
        "ix_scheduled_job_runs_job_type_started",
        "scheduled_job_runs",
        ["job_type", "started_at"],
    )
    op.create_index(
        "ix_scheduled_job_runs_status",
        "scheduled_job_runs",
        ["status"],
    )

    op.add_column(
        "reminders",
        sa.Column("idempotency_key", sa.Text(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_reminders_idempotency_key",
        "reminders",
        ["idempotency_key"],
    )


def downgrade() -> None:
    """Revert Phase 6 scheduler schema changes."""
    op.drop_constraint("uq_reminders_idempotency_key", "reminders", type_="unique")
    op.drop_column("reminders", "idempotency_key")
    op.drop_index("ix_scheduled_job_runs_status", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_job_type_started", table_name="scheduled_job_runs")
    op.drop_table("scheduled_job_runs")
