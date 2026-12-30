"""Audit log domain service."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog


async def write_audit(
    session: AsyncSession,
    *,
    actor_type: str,
    action: str,
    entity_type: str,
    entity_id: str,
    actor_id: UUID | str | None = None,
    before_state: dict | None = None,
    after_state: dict | None = None,
    reason: str | None = None,
    policy_rule: str | None = None,
    model_name: str | None = None,
    confidence: float | None = None,
    outcome: str = "SUCCESS",
    request_id: str | None = None,
) -> AuditLog:
    """Write an append-only audit record."""
    audit = AuditLog(
        actor_type=actor_type,
        actor_id=str(actor_id) if actor_id else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        before_state=before_state or {},
        after_state=after_state or {},
        reason=reason,
        policy_rule=policy_rule,
        model_name=model_name,
        confidence=confidence,
        outcome=outcome,
        request_id=request_id,
    )
    session.add(audit)
    await session.flush()
    return audit
