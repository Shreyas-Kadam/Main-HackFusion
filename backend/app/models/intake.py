"""Intake session draft model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.grievance import Grievance
    from app.models.user import CitizenProfile


class IntakeSession(Base):
    """Saved conversational and voice draft before citizen confirmation."""

    __tablename__ = "intake_sessions"
    __table_args__ = (
        sa.Index("ix_intake_sessions_citizen_status", "citizen_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    citizen_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("citizen_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="DRAFT",
    )
    language: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    raw_text: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    transcript_text: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    draft_payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    messages: Mapped[list[dict[str, Any]]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    )
    grievance_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("grievances.id", ondelete="SET NULL"),
        nullable=True,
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

    citizen: Mapped[CitizenProfile] = relationship(back_populates="intake_sessions")
    grievance: Mapped[Grievance | None] = relationship(back_populates="intake_sessions")
