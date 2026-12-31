"""Audit, AI execution, LLM gateway accounting, idempotency, and demo clock models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.grievance import Grievance


class AiExecutionRecord(Base):
    """Structured agent execution output, provider metadata, and evidence references."""

    __tablename__ = "ai_execution_records"
    __table_args__ = (
        sa.Index("ix_ai_execution_records_grievance_created", "grievance_id", "created_at"),
        sa.Index("ix_ai_execution_records_trace_id", "trace_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    grievance_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="CASCADE"),
        nullable=True,
    )
    intake_session_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("intake_sessions.id", ondelete="CASCADE"),
        nullable=True,
    )
    trace_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    workflow_run_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    node_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    agent_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    provider: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    model_name: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(sa.Integer(), nullable=True)
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    warnings: Mapped[list[Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    )
    output_payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    evidence_refs: Mapped[list[Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    )
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="COMPLETED",
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )

    grievance: Mapped[Grievance | None] = relationship(
        back_populates="ai_execution_records",
    )


class AuditLog(Base):
    """Append-only security and business audit log."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        sa.CheckConstraint("outcome IN ('SUCCESS', 'DENIED')", name="outcome_valid"),
        sa.Index("ix_audit_logs_entity_created", "entity_type", "entity_id", "created_at"),
        sa.Index("ix_audit_logs_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    actor_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    action: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    entity_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    entity_id: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    before_state: Mapped[dict[str, Any] | None] = mapped_column(
        postgresql.JSONB(),
        nullable=True,
    )
    after_state: Mapped[dict[str, Any] | None] = mapped_column(
        postgresql.JSONB(),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    policy_rule: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    model_name: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(sa.Numeric(5, 4), nullable=True)
    outcome: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="SUCCESS",
    )
    request_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


class LlmCache(Base):
    """Hash-keyed cache of structured model outputs (no raw sensitive text)."""

    __tablename__ = "llm_cache"

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    cache_key: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    model_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    prompt_version: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    response_payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )


class LlmUsage(Base):
    """Daily request and token counters per model for gateway budget guardrails."""

    __tablename__ = "llm_usage"
    __table_args__ = (
        sa.UniqueConstraint("usage_date", "model_name", name="usage_date_model"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    usage_date: Mapped[date] = mapped_column(sa.Date(), nullable=False)
    model_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    request_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    token_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )


class IdempotencyKey(Base):
    """Stored results for retry-safe idempotent operations."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        sa.UniqueConstraint("scope", "idempotency_key", name="scope_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    scope: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    request_hash: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="IN_PROGRESS",
    )
    response_payload: Mapped[dict[str, Any] | None] = mapped_column(
        postgresql.JSONB(),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )


class AppClock(Base):
    """Singleton demo clock offset table for simulated deadline and scan testing."""

    __tablename__ = "app_clock"
    __table_args__ = (
        sa.CheckConstraint("id = 1", name="singleton_row"),
    )

    id: Mapped[int] = mapped_column(
        sa.Integer(),
        primary_key=True,
        server_default="1",
    )
    offset_seconds: Mapped[int] = mapped_column(
        sa.BigInteger(),
        nullable=False,
        server_default="0",
    )
    fixed_now: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    updated_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="SET NULL"),
        nullable=True,
    )


class ScheduledJobRun(Base):
    """Durable execution log for scheduled background jobs (Phase 6)."""

    __tablename__ = "scheduled_job_runs"
    __table_args__ = (
        sa.Index("ix_scheduled_job_runs_job_type_started", "job_type", "started_at"),
        sa.Index("ix_scheduled_job_runs_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    job_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    execution_key: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="RUNNING",
    )
    instance_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    attempt_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="1",
    )
    scanned_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    processed_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    skipped_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    failed_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
    )
    error_summary: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    started_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
