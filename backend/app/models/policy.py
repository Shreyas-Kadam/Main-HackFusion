"""SQLAlchemy models for policy versions (Extension 1 slice file).

Shubham writes this slice file in Akash's models/ folder. Akash adds the
migration and registers the table. Until migration 0002 lands, these models
are importable but not yet mapped to real tables.

Owned by Shubham.
"""

from sqlalchemy import (
    Column, String, Text, DateTime, Integer, Boolean, ForeignKey
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base  # Akash owns app.database


class PolicyVersion(Base):
    """policy_versions table — migration 0002 (Akash)."""

    __tablename__ = "policy_versions"

    id = Column(String, primary_key=True, index=True)  # version like "V2"
    hash = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="draft")  # draft|active|superseded|rejected
    activated_at = Column(DateTime(timezone=True), nullable=True)
    activated_by = Column(String, nullable=True)
    error_summary = Column(Text, nullable=True)
    cases_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    evaluations = relationship("PolicyEvaluation", back_populates="version")


class PolicyEvaluation(Base):
    """policy_evaluations table — one row per grievance and policy version."""

    __tablename__ = "policy_evaluations"

    id = Column(String, primary_key=True, index=True)
    grievance_id = Column(String, ForeignKey("grievances.id"), nullable=False, index=True)
    policy_version_id = Column(String, ForeignKey("policy_versions.id"), nullable=False, index=True)
    decision = Column(String, nullable=False)  # route
    sensitive = Column(Boolean, default=False)
    review_required = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    version = relationship("PolicyVersion", back_populates="evaluations")


class LocalRule(Base):
    """local_rules table — overrides department/SLA for exact category+taluka."""

    __tablename__ = "local_rules"

    id = Column(String, primary_key=True, index=True)
    category_id = Column(String, nullable=False, index=True)
    taluka = Column(String, nullable=False, index=True)
    department_id = Column(String, nullable=True)
    sla_days = Column(Integer, nullable=True)
    review_required = Column(Boolean, default=False)
    evidence_mode = Column(String, nullable=True)  # Extension 4: paired_photos | work_note
    escalation_hours = Column(String, nullable=True)  # JSON: {"duty": 24, "supervisor": 12}
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PolicyField(Base):
    """policy_fields table — intake questions required per category."""

    __tablename__ = "policy_fields"

    id = Column(String, primary_key=True, index=True)
    category_id = Column(String, nullable=False, index=True)
    field_name = Column(String, nullable=False)
    field_type = Column(String, nullable=False)  # text | number | date | select
    required = Column(Boolean, default=True)
    options = Column(Text, nullable=True)  # JSON array for select fields
    created_at = Column(DateTime(timezone=True), server_default=func.now())
