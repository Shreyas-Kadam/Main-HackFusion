"""Initial core database schema for HackFusion.

Revision ID: 0001_core_schema
Revises:
Create Date: 2026-12-30 03:10:00+05:30

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_core_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create pgvector extension (if absent) and all core HackFusion tables."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("jurisdiction", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_departments"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
    )

    op.create_table(
        "profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), server_default="citizen", nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('citizen', 'officer', 'admin')",
            name="role_valid",
        ),
        sa.ForeignKeyConstraint(
            ["id"],
            ["auth.users.id"],
            name="fk_profiles_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_profiles"),
    )

    op.create_table(
        "citizen_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone_e164", sa.Text(), nullable=False),
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("preferred_language", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            name="fk_citizen_profiles_profile_id_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_citizen_profiles"),
        sa.UniqueConstraint("phone_e164", name="uq_citizen_profiles_phone_e164"),
        sa.UniqueConstraint("profile_id", name="uq_citizen_profiles_profile_id"),
    )

    op.create_table(
        "officer_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "can_review_sensitive",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "is_department_head",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("officer_level", sa.Text(), server_default="duty", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "officer_level IN ('duty', 'supervisor', 'senior')",
            name="officer_level_valid",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_officer_profiles_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            name="fk_officer_profiles_profile_id_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_officer_profiles"),
        sa.UniqueConstraint("profile_id", name="uq_officer_profiles_profile_id"),
    )
    op.create_index(
        "ix_officer_profiles_department_id",
        "officer_profiles",
        ["department_id"],
        unique=False,
    )

    op.create_table(
        "phone_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone_e164", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            name="fk_phone_verifications_profile_id_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_phone_verifications"),
    )
    op.create_index(
        "ix_phone_verifications_profile_id",
        "phone_verifications",
        ["profile_id"],
        unique=False,
    )

    op.create_table(
        "grievance_categories",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sla_days", sa.Integer(), nullable=False),
        sa.Column("sensitive", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "identity_hiding",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "allow_auto_resolve",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "priority_default",
            sa.Text(),
            server_default="MEDIUM",
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_grievance_categories_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_grievance_categories"),
    )

    op.create_table(
        "incidents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("category_id", sa.Text(), nullable=True),
        sa.Column("taluka", sa.Text(), nullable=True),
        sa.Column("locality", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="OPEN", nullable=False),
        sa.Column("grievance_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["grievance_categories.id"],
            name="fk_incidents_category_id_grievance_categories",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_incidents"),
    )
    op.create_index(
        "ix_incidents_category_location",
        "incidents",
        ["category_id", "taluka", "locality"],
        unique=False,
    )

    op.create_table(
        "grievances",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tracking_no", sa.Text(), nullable=False),
        sa.Column("citizen_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Text(), nullable=True),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("normalized_text_en", sa.Text(), nullable=True),
        sa.Column("original_language", sa.Text(), nullable=True),
        sa.Column("taluka", sa.Text(), nullable=True),
        sa.Column("locality", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="SUBMITTED", nullable=False),
        sa.Column("workflow_state", sa.Text(), server_default="PENDING", nullable=False),
        sa.Column("priority", sa.Text(), nullable=True),
        sa.Column("priority_score", sa.Integer(), nullable=True),
        sa.Column("sensitive", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "identity_hiding",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("sla_days", sa.Integer(), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("breach_risk", sa.Numeric(), nullable=True),
        sa.Column("incident_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "current_department_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("current_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("sentiment", sa.Text(), nullable=True),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('SUBMITTED', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', "
            "'RESOLVED', 'CLOSED', 'REOPENED')",
            name="status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["grievance_categories.id"],
            name="fk_grievances_category_id_grievance_categories",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["citizen_id"],
            ["citizen_profiles.id"],
            name="fk_grievances_citizen_id_citizen_profiles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_department_id"],
            ["departments.id"],
            name="fk_grievances_current_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["current_officer_id"],
            ["officer_profiles.id"],
            name="fk_grievances_current_officer_id_officer_profiles",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_grievances_incident_id_incidents",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_grievances"),
        sa.UniqueConstraint("idempotency_key", name="uq_grievances_idempotency_key"),
        sa.UniqueConstraint("tracking_no", name="uq_grievances_tracking_no"),
    )
    op.create_index(
        "ix_grievances_category_location_date",
        "grievances",
        ["category_id", "taluka", "locality", "submitted_at"],
        unique=False,
    )
    op.create_index("ix_grievances_citizen_id", "grievances", ["citizen_id"], unique=False)
    op.create_index(
        "ix_grievances_department_status",
        "grievances",
        ["current_department_id", "status"],
        unique=False,
    )
    op.create_index("ix_grievances_incident_id", "grievances", ["incident_id"], unique=False)
    op.create_index("ix_grievances_sla_due_at", "grievances", ["sla_due_at"], unique=False)
    op.create_index(
        "ix_grievances_submitted_cursor",
        "grievances",
        ["submitted_at", "id"],
        unique=False,
    )

    op.create_table(
        "grievance_embeddings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("dimension", sa.Integer(), server_default="768", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "dimension = 768",
            name="embedding_dimension_768",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_grievance_embeddings_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_grievance_embeddings"),
        sa.UniqueConstraint("grievance_id", name="uq_grievance_embeddings_grievance_id"),
    )
    op.create_index(
        "ix_grievance_embeddings_hnsw",
        "grievance_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "historical_grievances",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_case_id", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Text(), nullable=True),
        sa.Column("taluka", sa.Text(), nullable=True),
        sa.Column("locality", sa.Text(), nullable=True),
        sa.Column("complaint_text", sa.Text(), nullable=False),
        sa.Column("resolution_summary", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("sla_outcome", sa.Text(), nullable=True),
        sa.Column("resolved_days", sa.Integer(), nullable=True),
        sa.Column(
            "provenance",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["grievance_categories.id"],
            name="fk_historical_grievances_category_id_grievance_categories",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_historical_grievances"),
        sa.UniqueConstraint("source_case_id", name="uq_historical_grievances_source_case_id"),
    )
    op.create_index(
        "ix_historical_grievances_category_taluka",
        "historical_grievances",
        ["category_id", "taluka"],
        unique=False,
    )

    op.create_table(
        "historical_embeddings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("historical_grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("prefix_version", sa.Text(), nullable=True),
        sa.Column("dimension", sa.Integer(), server_default="768", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "dimension = 768",
            name="historical_embedding_dimension_768",
        ),
        sa.ForeignKeyConstraint(
            ["historical_grievance_id"],
            ["historical_grievances.id"],
            name="fk_historical_embeddings_historical_grievance_id_histor_2a4c",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_historical_embeddings"),
        sa.UniqueConstraint(
            "historical_grievance_id",
            name="uq_historical_embeddings_historical_grievance_id",
        ),
    )
    op.create_index(
        "ix_historical_embeddings_hnsw",
        "historical_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "intake_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("citizen_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), server_default="DRAFT", nullable=False),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("transcript_text", sa.Text(), nullable=True),
        sa.Column(
            "draft_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "messages",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["citizen_id"],
            ["citizen_profiles.id"],
            name="fk_intake_sessions_citizen_id_citizen_profiles",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_intake_sessions_grievance_id_grievances",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_intake_sessions"),
    )
    op.create_index(
        "ix_intake_sessions_citizen_status",
        "intake_sessions",
        ["citizen_id", "status"],
        unique=False,
    )

    op.create_table(
        "assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "assigned_by_type",
            sa.Text(),
            server_default="SYSTEM",
            nullable=False,
        ),
        sa.Column("assigned_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("unassigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["assigned_by_id"],
            ["profiles.id"],
            name="fk_assignments_assigned_by_id_profiles",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_assignments_department_id_departments",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_assignments_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["officer_id"],
            ["officer_profiles.id"],
            name="fk_assignments_officer_id_officer_profiles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_assignments"),
    )
    op.create_index(
        "ix_assignments_grievance_active",
        "assignments",
        ["grievance_id", "is_active"],
        unique=False,
    )
    op.create_index("ix_assignments_officer_id", "assignments", ["officer_id"], unique=False)

    op.create_table(
        "work_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assignment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="CREATED", nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("external_reference", sa.Text(), nullable=True),
        sa.Column("mock_webhook_status", sa.Text(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["assignments.id"],
            name="fk_work_orders_assignment_id_assignments",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_work_orders_department_id_departments",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_work_orders_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_work_orders"),
        sa.UniqueConstraint("idempotency_key", name="uq_work_orders_idempotency_key"),
    )
    op.create_index(
        "ix_work_orders_department_status",
        "work_orders",
        ["department_id", "status"],
        unique=False,
    )
    op.create_index("ix_work_orders_grievance_id", "work_orders", ["grievance_id"], unique=False)

    op.create_table(
        "grievance_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "to_status IN ('SUBMITTED', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', "
            "'RESOLVED', 'CLOSED', 'REOPENED')",
            name="to_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["profiles.id"],
            name="fk_grievance_status_history_actor_id_profiles",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_grievance_status_history_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_grievance_status_history"),
    )
    op.create_index(
        "ix_grievance_status_history_grievance_created",
        "grievance_status_history",
        ["grievance_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_notifications_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_profile_id"],
            ["profiles.id"],
            name="fk_notifications_recipient_profile_id_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index(
        "ix_notifications_recipient_created",
        "notifications",
        ["recipient_profile_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "human_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("review_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="PENDING", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "requested_by_type",
            sa.Text(),
            server_default="AI_SYSTEM",
            nullable=False,
        ),
        sa.Column("reviewer_profile_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column(
            "decision_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'MODIFIED', 'INFO_REQUESTED')",
            name="review_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_human_reviews_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_profile_id"],
            ["profiles.id"],
            name="fk_human_reviews_reviewer_profile_id_profiles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_human_reviews"),
    )
    op.create_index(
        "ix_human_reviews_grievance_status",
        "human_reviews",
        ["grievance_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_human_reviews_status_created",
        "human_reviews",
        ["status", "created_at"],
        unique=False,
    )

    op.create_table(
        "sla_escalations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("escalation_level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "triggered_by",
            sa.Text(),
            server_default="SLA_SCAN",
            nullable=False,
        ),
        sa.Column(
            "assigned_to_officer_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to_officer_id"],
            ["officer_profiles.id"],
            name="fk_sla_escalations_assigned_to_officer_id_officer_profiles",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_sla_escalations_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sla_escalations"),
        sa.UniqueConstraint("idempotency_key", name="uq_sla_escalations_idempotency_key"),
    )
    op.create_index(
        "ix_sla_escalations_grievance_created",
        "sla_escalations",
        ["grievance_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "workflow_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("thread_id", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="QUEUED", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_workflow_jobs_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workflow_jobs"),
    )
    op.create_index("ix_workflow_jobs_grievance_id", "workflow_jobs", ["grievance_id"], unique=False)
    op.create_index("ix_workflow_jobs_status", "workflow_jobs", ["status"], unique=False)

    op.create_table(
        "ai_execution_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("grievance_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("intake_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("trace_id", sa.Text(), nullable=True),
        sa.Column("workflow_run_id", sa.Text(), nullable=True),
        sa.Column("node_name", sa.Text(), nullable=False),
        sa.Column("agent_name", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "token_usage",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "output_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "evidence_refs",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default="COMPLETED", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["grievance_id"],
            ["grievances.id"],
            name="fk_ai_execution_records_grievance_id_grievances",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["intake_session_id"],
            ["intake_sessions.id"],
            name="fk_ai_execution_records_intake_session_id_intake_sessions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_execution_records"),
    )
    op.create_index(
        "ix_ai_execution_records_grievance_created",
        "ai_execution_records",
        ["grievance_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_execution_records_trace_id",
        "ai_execution_records",
        ["trace_id"],
        unique=False,
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("policy_rule", sa.Text(), nullable=True),
        sa.Column("model_name", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("outcome", sa.Text(), server_default="SUCCESS", nullable=False),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ('SUCCESS', 'DENIED')",
            name="outcome_valid",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_index(
        "ix_audit_logs_entity_created",
        "audit_logs",
        ["entity_type", "entity_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "llm_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cache_key", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=False),
        sa.Column(
            "response_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_llm_cache"),
        sa.UniqueConstraint("cache_key", name="uq_llm_cache_cache_key"),
    )

    op.create_table(
        "llm_usage",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("request_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("token_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_llm_usage"),
        sa.UniqueConstraint("usage_date", "model_name", name="uq_llm_usage_usage_date_model"),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="IN_PROGRESS", nullable=False),
        sa.Column(
            "response_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_keys"),
        sa.UniqueConstraint("scope", "idempotency_key", name="uq_idempotency_keys_scope_key"),
    )

    op.create_table(
        "app_clock",
        sa.Column("id", sa.Integer(), server_default="1", nullable=False),
        sa.Column("offset_seconds", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("fixed_now", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_by_profile_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="singleton_row"),
        sa.ForeignKeyConstraint(
            ["updated_by_profile_id"],
            ["profiles.id"],
            name="fk_app_clock_updated_by_profile_id_profiles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_app_clock"),
    )


def downgrade() -> None:
    """Drop all core HackFusion tables in reverse dependency order."""
    op.drop_table("app_clock")
    op.drop_table("idempotency_keys")
    op.drop_table("llm_usage")
    op.drop_table("llm_cache")

    op.drop_index("ix_audit_logs_entity_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_ai_execution_records_trace_id", table_name="ai_execution_records")
    op.drop_index(
        "ix_ai_execution_records_grievance_created",
        table_name="ai_execution_records",
    )
    op.drop_table("ai_execution_records")

    op.drop_index("ix_workflow_jobs_status", table_name="workflow_jobs")
    op.drop_index("ix_workflow_jobs_grievance_id", table_name="workflow_jobs")
    op.drop_table("workflow_jobs")

    op.drop_index("ix_sla_escalations_grievance_created", table_name="sla_escalations")
    op.drop_table("sla_escalations")

    op.drop_index("ix_human_reviews_status_created", table_name="human_reviews")
    op.drop_index("ix_human_reviews_grievance_status", table_name="human_reviews")
    op.drop_table("human_reviews")

    op.drop_index("ix_notifications_recipient_created", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index(
        "ix_grievance_status_history_grievance_created",
        table_name="grievance_status_history",
    )
    op.drop_table("grievance_status_history")

    op.drop_index("ix_work_orders_grievance_id", table_name="work_orders")
    op.drop_index("ix_work_orders_department_status", table_name="work_orders")
    op.drop_table("work_orders")

    op.drop_index("ix_assignments_officer_id", table_name="assignments")
    op.drop_index("ix_assignments_grievance_active", table_name="assignments")
    op.drop_table("assignments")

    op.drop_index("ix_intake_sessions_citizen_status", table_name="intake_sessions")
    op.drop_table("intake_sessions")

    op.drop_index(
        "ix_historical_embeddings_hnsw",
        table_name="historical_embeddings",
        postgresql_using="hnsw",
    )
    op.drop_table("historical_embeddings")

    op.drop_index(
        "ix_historical_grievances_category_taluka",
        table_name="historical_grievances",
    )
    op.drop_table("historical_grievances")

    op.drop_index(
        "ix_grievance_embeddings_hnsw",
        table_name="grievance_embeddings",
        postgresql_using="hnsw",
    )
    op.drop_table("grievance_embeddings")

    op.drop_index("ix_grievances_submitted_cursor", table_name="grievances")
    op.drop_index("ix_grievances_sla_due_at", table_name="grievances")
    op.drop_index("ix_grievances_incident_id", table_name="grievances")
    op.drop_index("ix_grievances_department_status", table_name="grievances")
    op.drop_index("ix_grievances_citizen_id", table_name="grievances")
    op.drop_index("ix_grievances_category_location_date", table_name="grievances")
    op.drop_table("grievances")

    op.drop_index("ix_incidents_category_location", table_name="incidents")
    op.drop_table("incidents")

    op.drop_table("grievance_categories")

    op.drop_index("ix_phone_verifications_profile_id", table_name="phone_verifications")
    op.drop_table("phone_verifications")

    op.drop_index("ix_officer_profiles_department_id", table_name="officer_profiles")
    op.drop_table("officer_profiles")

    op.drop_table("citizen_profiles")
    op.drop_table("profiles")
    op.drop_table("departments")
