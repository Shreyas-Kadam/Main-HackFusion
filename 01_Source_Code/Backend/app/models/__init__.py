"""Core ORM model exports registered on Base.metadata for Migration 0001."""

from __future__ import annotations

from app.database.session import Base
from app.models.audit import (
    AiExecutionRecord,
    AppClock,
    AuditLog,
    IdempotencyKey,
    LlmCache,
    LlmUsage,
    ScheduledJobRun,
)
from app.models.grievance import (
    Assignment,
    EscalationTrigger,
    Grievance,
    GrievanceCategory,
    GrievanceDeadline,
    GrievanceEmbedding,
    GrievanceStatusHistory,
    HistoricalEmbedding,
    HistoricalGrievance,
    LocalRule,
    PolicyEvaluation,
    PolicyField,
    PolicyVersion,
    RepairEvidence,
    SlaEscalation,
    TaskDependency,
    TaskTransfer,
    WorkflowJob,
    WorkOrder,
)
from app.models.incident import Incident
from app.models.intake import IntakeSession
from app.models.notification import Notification
from app.models.recurrence import RecurrenceFinding, Reminder
from app.models.review import HumanReview
from app.models.user import (
    CitizenProfile,
    Department,
    OfficerProfile,
    PhoneVerification,
    Profile,
)

__all__ = [
    "AiExecutionRecord",
    "AppClock",
    "Assignment",
    "AuditLog",
    "Base",
    "CitizenProfile",
    "Department",
    "EscalationTrigger",
    "Grievance",
    "GrievanceCategory",
    "GrievanceDeadline",
    "GrievanceEmbedding",
    "GrievanceStatusHistory",
    "HistoricalEmbedding",
    "HistoricalGrievance",
    "HumanReview",
    "IdempotencyKey",
    "Incident",
    "IntakeSession",
    "LlmCache",
    "LlmUsage",
    "LocalRule",
    "Notification",
    "OfficerProfile",
    "PhoneVerification",
    "PolicyEvaluation",
    "PolicyField",
    "PolicyVersion",
    "Profile",
    "RecurrenceFinding",
    "Reminder",
    "RepairEvidence",
    "ScheduledJobRun",
    "SlaEscalation",
    "TaskDependency",
    "TaskTransfer",
    "WorkOrder",
    "WorkflowJob",
]
