"""Core grievance, category master, embedding, assignment, status history, and SLA models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.audit import AiExecutionRecord
    from app.models.incident import Incident
    from app.models.intake import IntakeSession
    from app.models.notification import Notification
    from app.models.review import HumanReview
    from app.models.user import CitizenProfile, Department, OfficerProfile

GRIEVANCE_STATUSES = (
    "SUBMITTED",
    "IN_REVIEW",
    "ASSIGNED",
    "IN_PROGRESS",
    "RESOLVED",
    "CLOSED",
    "REOPENED",
)
GRIEVANCE_STATUS_CHECK = (
    "status IN ('SUBMITTED', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', "
    "'RESOLVED', 'CLOSED', 'REOPENED')"
)
STATUS_HISTORY_TO_CHECK = (
    "to_status IN ('SUBMITTED', 'IN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', "
    "'RESOLVED', 'CLOSED', 'REOPENED')"
)
EMBEDDING_DIMENSION = 768


class GrievanceCategory(Base):
    """Official Category Master defining default department, SLA, and policy flags."""

    __tablename__ = "grievance_categories"

    id: Mapped[str] = mapped_column(sa.Text(), primary_key=True)
    name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    sla_days: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    sensitive: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    identity_hiding: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    allow_auto_resolve: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    priority_default: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="MEDIUM",
    )
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.true(),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )

    department: Mapped[Department | None] = relationship(back_populates="categories")
    grievances: Mapped[list[Grievance]] = relationship(back_populates="category")


class Grievance(Base):
    """Core citizen grievance record."""

    __tablename__ = "grievances"
    __table_args__ = (
        sa.CheckConstraint(GRIEVANCE_STATUS_CHECK, name="status_valid"),
        sa.Index("ix_grievances_citizen_id", "citizen_id"),
        sa.Index("ix_grievances_department_status", "current_department_id", "status"),
        sa.Index(
            "ix_grievances_category_location_date",
            "category_id",
            "taluka",
            "locality",
            "submitted_at",
        ),
        sa.Index("ix_grievances_sla_due_at", "sla_due_at"),
        sa.Index("ix_grievances_incident_id", "incident_id"),
        sa.Index("ix_grievances_submitted_cursor", "submitted_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    tracking_no: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    citizen_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("citizen_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category_id: Mapped[str | None] = mapped_column(
        sa.Text(),
        sa.ForeignKey("grievance_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    original_text: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    normalized_text_en: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    original_language: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    taluka: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    locality: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="SUBMITTED",
    )
    workflow_state: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="PENDING",
    )
    priority: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    priority_score: Mapped[int | None] = mapped_column(sa.Integer(), nullable=True)
    sensitive: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    identity_hiding: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    sla_days: Mapped[int | None] = mapped_column(sa.Integer(), nullable=True)
    sla_due_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    breach_risk: Mapped[Decimal | None] = mapped_column(sa.Numeric(), nullable=True)
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("incidents.id", ondelete="SET NULL"),
        nullable=True,
    )
    current_department_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    current_officer_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("officer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        sa.Text(),
        unique=True,
        nullable=True,
    )
    sentiment: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    citizen: Mapped[CitizenProfile] = relationship(back_populates="grievances")
    category: Mapped[GrievanceCategory | None] = relationship(back_populates="grievances")
    incident: Mapped[Incident | None] = relationship(back_populates="grievances")
    current_department: Mapped[Department | None] = relationship(
        foreign_keys=[current_department_id],
    )
    current_officer: Mapped[OfficerProfile | None] = relationship(
        foreign_keys=[current_officer_id],
    )
    embedding: Mapped[GrievanceEmbedding | None] = relationship(
        back_populates="grievance",
        uselist=False,
    )
    assignments: Mapped[list[Assignment]] = relationship(back_populates="grievance")
    work_orders: Mapped[list[WorkOrder]] = relationship(back_populates="grievance")
    status_history: Mapped[list[GrievanceStatusHistory]] = relationship(
        back_populates="grievance",
    )
    notifications: Mapped[list[Notification]] = relationship(back_populates="grievance")
    human_reviews: Mapped[list[HumanReview]] = relationship(back_populates="grievance")
    sla_escalations: Mapped[list[SlaEscalation]] = relationship(back_populates="grievance")
    ai_execution_records: Mapped[list[AiExecutionRecord]] = relationship(
        back_populates="grievance",
    )
    intake_sessions: Mapped[list[IntakeSession]] = relationship(back_populates="grievance")


class GrievanceEmbedding(Base):
    """Live grievance 768-dimension semantic vector for RAG and duplicate checks."""

    __tablename__ = "grievance_embeddings"
    __table_args__ = (
        sa.CheckConstraint(
            f"dimension = {EMBEDDING_DIMENSION}",
            name="embedding_dimension_768",
        ),
        sa.Index(
            "ix_grievance_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(EMBEDDING_DIMENSION),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    dimension: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default=str(EMBEDDING_DIMENSION),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    grievance: Mapped[Grievance] = relationship(back_populates="embedding")


class HistoricalGrievance(Base):
    """Imported historical grievance cases kept separate from live citizen records."""

    __tablename__ = "historical_grievances"
    __table_args__ = (
        sa.Index("ix_historical_grievances_category_taluka", "category_id", "taluka"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    source_case_id: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    category_id: Mapped[str | None] = mapped_column(
        sa.Text(),
        sa.ForeignKey("grievance_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    taluka: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    locality: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    complaint_text: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    resolution_summary: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    sla_outcome: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    resolved_days: Mapped[int | None] = mapped_column(sa.Integer(), nullable=True)
    provenance: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    occurred_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    embedding: Mapped[HistoricalEmbedding | None] = relationship(
        back_populates="historical_grievance",
        uselist=False,
    )


class HistoricalEmbedding(Base):
    """Historical case 768-dimension vector for semantic RAG retrieval."""

    __tablename__ = "historical_embeddings"
    __table_args__ = (
        sa.CheckConstraint(
            f"dimension = {EMBEDDING_DIMENSION}",
            name="historical_embedding_dimension_768",
        ),
        sa.Index(
            "ix_historical_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    historical_grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("historical_grievances.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    embedding: Mapped[list[float]] = mapped_column(
        Vector(EMBEDDING_DIMENSION),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    prefix_version: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    dimension: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default=str(EMBEDDING_DIMENSION),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    historical_grievance: Mapped[HistoricalGrievance] = relationship(
        back_populates="embedding",
    )


class Assignment(Base):
    """Department and officer assignment history for a grievance."""

    __tablename__ = "assignments"
    __table_args__ = (
        sa.Index("ix_assignments_grievance_active", "grievance_id", "is_active"),
        sa.Index("ix_assignments_officer_id", "officer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    officer_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("officer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_by_type: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="SYSTEM",
    )
    assigned_by_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.true(),
    )
    assigned_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    unassigned_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    grievance: Mapped[Grievance] = relationship(back_populates="assignments")
    officer: Mapped[OfficerProfile | None] = relationship(back_populates="assignments")


class WorkOrder(Base):
    """Work order instructions and mock department webhook status."""

    __tablename__ = "work_orders"
    __table_args__ = (
        sa.Index("ix_work_orders_grievance_id", "grievance_id"),
        sa.Index("ix_work_orders_department_status", "department_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=False,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("assignments.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        sa.Text(),
        unique=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="CREATED",
    )
    instructions: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    mock_webhook_status: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    grievance: Mapped[Grievance] = relationship(back_populates="work_orders")


class GrievanceStatusHistory(Base):
    """Append-only grievance status transition timeline."""

    __tablename__ = "grievance_status_history"
    __table_args__ = (
        sa.CheckConstraint(STATUS_HISTORY_TO_CHECK, name="to_status_valid"),
        sa.Index("ix_grievance_status_history_grievance_created", "grievance_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_status: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    to_status: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    actor_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    grievance: Mapped[Grievance] = relationship(back_populates="status_history")


class SlaEscalation(Base):
    """Core SLA escalation events and levels."""

    __tablename__ = "sla_escalations"
    __table_args__ = (
        sa.Index("ix_sla_escalations_grievance_created", "grievance_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=False,
    )
    escalation_level: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="1",
    )
    reason: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    triggered_by: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="SLA_SCAN",
    )
    assigned_to_officer_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("officer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        sa.Text(),
        unique=True,
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    grievance: Mapped[Grievance] = relationship(back_populates="sla_escalations")


class WorkflowJob(Base):
    """Durable background workflow dispatch and status tracking."""

    __tablename__ = "workflow_jobs"
    __table_args__ = (
        sa.Index("ix_workflow_jobs_grievance_id", "grievance_id"),
        sa.Index("ix_workflow_jobs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=False,
    )
    thread_id: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="QUEUED",
    )
    attempt_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    last_error: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
    started_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
