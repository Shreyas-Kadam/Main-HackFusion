"""Human-in-the-loop review model."""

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


class HumanReview(Base):
    """Pending and completed human review decisions for sensitive or uncertain cases."""

    __tablename__ = "human_reviews"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'MODIFIED', 'INFO_REQUESTED')",
            name="review_status_valid",
        ),
        sa.Index("ix_human_reviews_grievance_status", "grievance_id", "status"),
        sa.Index("ix_human_reviews_status_created", "status", "created_at"),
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
    review_type: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="PENDING",
    )
    reason: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    requested_by_type: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="AI_SYSTEM",
    )
    reviewer_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision_notes: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    decision_payload: Mapped[dict[str, Any]] = mapped_column(
        postgresql.JSONB(),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    grievance: Mapped[Grievance] = relationship(back_populates="human_reviews")
