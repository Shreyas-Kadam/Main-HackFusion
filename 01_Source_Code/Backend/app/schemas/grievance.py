"""Grievance-related Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.grievance import GRIEVANCE_STATUSES

GrievanceStatus = Literal[tuple(GRIEVANCE_STATUSES)]  # type: ignore[valid-type]


class GrievanceCreate(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=255)
    category_id: str | None = None
    original_text: str = Field(min_length=1, max_length=10000)
    original_language: str | None = None
    taluka: str | None = None
    locality: str | None = None


class GrievanceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tracking_no: str
    status: GrievanceStatus
    category_id: str | None = None
    priority: str | None = None
    sensitive: bool = False
    sla_due_at: datetime | None = None
    breach_risk: float | None = None
    current_department_id: UUID | None = None
    current_officer_id: UUID | None = None
    submitted_at: datetime
    updated_at: datetime


class GrievanceDetail(GrievanceSummary):
    citizen_id: UUID
    original_text: str | None = None
    normalized_text_en: str | None = None
    original_language: str | None = None
    taluka: str | None = None
    locality: str | None = None
    workflow_state: str
    identity_hiding: bool = False
    incident_id: UUID | None = None
    sentiment: str | None = None
    ai_summary: str | None = None
    escalation_level: int = 0
    resolved_at: datetime | None = None
    closed_at: datetime | None = None


class StatusUpdateRequest(BaseModel):
    status: GrievanceStatus
    note: str | None = None


class AssignmentRequest(BaseModel):
    department_id: UUID
    officer_id: UUID | None = None
    reason: str | None = None
