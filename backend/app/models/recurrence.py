"""Extension models: Reminder (Ext 5), RecurrenceFinding (Ext 6), etc."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.grievance import Grievance


class Reminder(Base):
    """Reminders for silent citizens and pending confirmations (Extension 5)."""

    __tablename__ = "reminders"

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
    reminder_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    channel: Mapped[str] = mapped_column(sa.Text(), server_default="in_app", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(
        sa.Text(), unique=True, nullable=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )

    grievance: Mapped[Grievance | None] = relationship(back_populates="reminders")


class RecurrenceFinding(Base):
    """Recurring problem findings (Extension 6)."""

    __tablename__ = "recurrence_findings"

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    taluka: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    locality: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    episode_count: Mapped[int] = mapped_column(sa.Integer(), server_default="0", nullable=False)
    first_episode_date: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )
    last_repair_date: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )
    related_category_ids: Mapped[list[str]] = mapped_column(
        postgresql.JSONB(astext_type=sa.Text()),
        server_default=sa.text("'[]'::jsonb"),
        nullable=False,
    )
    finding: Mapped[str] = mapped_column(sa.Text(), server_default="none", nullable=False)
    proposed_inspection: Mapped[bool] = mapped_column(
        sa.Boolean(), server_default=sa.false(), nullable=False
    )
    officer_decision: Mapped[str] = mapped_column(
        sa.Text(), server_default="pending", nullable=False
    )
    decided_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )
