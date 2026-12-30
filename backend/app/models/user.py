"""Core user, profile, department, and phone verification models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.grievance import Assignment, Grievance, GrievanceCategory
    from app.models.intake import IntakeSession
    from app.models.notification import Notification


class Department(Base):
    """Official department master and jurisdiction."""

    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    code: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    jurisdiction: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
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

    officers: Mapped[list[OfficerProfile]] = relationship(back_populates="department")
    categories: Mapped[list[GrievanceCategory]] = relationship(back_populates="department")


class Profile(Base):
    """Application user profile linked 1-to-1 with Supabase auth.users."""

    __tablename__ = "profiles"
    __table_args__ = (
        sa.CheckConstraint("role IN ('citizen', 'officer', 'admin')", name="role_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("auth.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    email: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    display_name: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    role: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="citizen",
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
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

    citizen_profile: Mapped[CitizenProfile | None] = relationship(
        back_populates="profile",
        uselist=False,
    )
    officer_profile: Mapped[OfficerProfile | None] = relationship(
        back_populates="profile",
        uselist=False,
    )
    notifications: Mapped[list[Notification]] = relationship(back_populates="recipient")


class CitizenProfile(Base):
    """Citizen-specific verified phone and preferences."""

    __tablename__ = "citizen_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    phone_e164: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    phone_verified_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
    )
    preferred_language: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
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

    profile: Mapped[Profile] = relationship(back_populates="citizen_profile")
    grievances: Mapped[list[Grievance]] = relationship(back_populates="citizen")
    intake_sessions: Mapped[list[IntakeSession]] = relationship(back_populates="citizen")


class OfficerProfile(Base):
    """Officer department scope, review privilege, and escalation level."""

    __tablename__ = "officer_profiles"
    __table_args__ = (
        sa.CheckConstraint(
            "officer_level IN ('duty', 'supervisor', 'senior')",
            name="officer_level_valid",
        ),
        sa.Index("ix_officer_profiles_department_id", "department_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    can_review_sensitive: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    is_department_head: Mapped[bool] = mapped_column(
        sa.Boolean(),
        nullable=False,
        server_default=sa.false(),
    )
    officer_level: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="duty",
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

    profile: Mapped[Profile] = relationship(back_populates="officer_profile")
    department: Mapped[Department | None] = relationship(back_populates="officers")
    assignments: Mapped[list[Assignment]] = relationship(back_populates="officer")


class PhoneVerification(Base):
    """Phone OTP verification metadata for onboarding auditability."""

    __tablename__ = "phone_verifications"
    __table_args__ = (
        sa.Index("ix_phone_verifications_profile_id", "profile_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    phone_e164: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    provider: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str] = mapped_column(
        sa.Text(),
        nullable=False,
        server_default="pending",
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
