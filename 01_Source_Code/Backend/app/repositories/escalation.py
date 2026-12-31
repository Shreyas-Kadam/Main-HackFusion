"""Escalation repository."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import SlaEscalation


async def create_sla_escalation(
    session: AsyncSession,
    *,
    grievance_id: UUID,
    escalation_level: int,
    reason: str,
    triggered_by: str = "SLA_SCAN",
    assigned_to_officer_id: UUID | None = None,
    idempotency_key: str | None = None,
    metadata: dict | None = None,
) -> SlaEscalation:
    escalation = SlaEscalation(
        grievance_id=grievance_id,
        escalation_level=escalation_level,
        reason=reason,
        triggered_by=triggered_by,
        assigned_to_officer_id=assigned_to_officer_id,
        idempotency_key=idempotency_key,
        metadata_json=metadata or {},
    )
    session.add(escalation)
    await session.flush()
    return escalation


async def list_sla_escalations(
    session: AsyncSession,
    *,
    grievance_id: UUID | None = None,
    limit: int = 20,
):
    query = select(SlaEscalation)
    if grievance_id:
        query = query.where(SlaEscalation.grievance_id == grievance_id)
    query = query.order_by(desc(SlaEscalation.created_at)).limit(limit)
    result = await session.execute(query)
    return list(result.scalars().all())
