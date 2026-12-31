"""Incident grouping model for related grievances."""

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


class Incident(Base):
    """Group of related grievance references without deleting individual records."""

    __tablename__ = "incidents"
    __table_args__ = (
        sa.Index("ix_incidents_category_location", "category_id", "taluka", "locality"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    category_id: Mapped[str | None] = mapped_column(
        sa.Text(),
        sa.ForeignKey("grievance_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    taluka: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    locality: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="OPEN",
    )
    grievance_count: Mapped[int] = mapped_column(
        sa.Integer(),
        nullable=False,
        server_default="0",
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
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )

    grievances: Mapped[list[Grievance]] = relationship(back_populates="incident")
