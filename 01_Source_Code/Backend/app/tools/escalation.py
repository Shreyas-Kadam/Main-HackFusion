"""Escalation tools: escalate_grievance."""

from __future__ import annotations

import logging
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.models.grievance import Grievance, SlaEscalation
from app.policy.authorize import authorize
from app.repositories.escalation import create_sla_escalation, list_sla_escalations
from app.services.audit import write_audit
from app.tools.registry import register_tool

logger = logging.getLogger(__name__)

MAX_ESCALATION_LEVEL = 3
_GRIEVANCE_NOT_ACCESSIBLE_ERROR = "authorization_denied: grievance_not_accessible"
_NORMALIZED_GRIEVANCE_DENIAL_REASONS = (
    "outside_officer_department_scope",
    "sensitive_review_permission_required",
    "cross_citizen_access_denied",
)


class EscalateInput(BaseModel):
    grievance_id: str
    trigger_key: str
    actor_id: str | None = None
    reason: str | None = None


async def _find_by_idempotency_key(
    session: AsyncSession, idempotency_key: str
) -> SlaEscalation | None:
    result = await session.execute(
        select(SlaEscalation).where(SlaEscalation.idempotency_key == idempotency_key)
    )
    return result.scalar_one_or_none()


async def _lock_grievance(session: AsyncSession, grievance_uuid: UUID) -> Grievance | None:
    query = select(Grievance).where(Grievance.id == grievance_uuid)
    if hasattr(session, "bind") and session.bind is not None:
        query = query.with_for_update()
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def _run_escalate(
    session: AsyncSession,
    inp: EscalateInput,
    *,
    actor_type: str,
    commit: bool,
) -> dict:
    trigger_key = (inp.trigger_key or "").strip()
    if not trigger_key:
        return {
            "action": "escalate_grievance",
            "grievance_id": inp.grievance_id,
            "trigger_key": inp.trigger_key,
            "success": False,
            "error": "trigger_key_required",
        }

    try:
        grievance_uuid = UUID(inp.grievance_id)
    except (ValueError, TypeError):
        return {
            "action": "escalate_grievance",
            "grievance_id": inp.grievance_id,
            "trigger_key": trigger_key,
            "success": False,
            "error": "invalid_uuid",
        }

    grievance = await _lock_grievance(session, grievance_uuid)
    if grievance is None:
        await authorize(
            actor_type=actor_type,
            actor_id=inp.actor_id or "",
            action="escalate_grievance",
            grievance_id=inp.grievance_id,
            db=session,
        )
        logger.warning(
            "Authorization denied actor_type=%s actor_id=%s action=escalate_grievance reason=grievance_not_found",
            actor_type,
            (inp.actor_id or "")[:12] or "none",
        )
        raise PermissionError(_GRIEVANCE_NOT_ACCESSIBLE_ERROR)

    try:
        await authorize(
            actor_type=actor_type,
            actor_id=inp.actor_id or "",
            action="escalate_grievance",
            grievance_id=inp.grievance_id,
            grievance=grievance,
            grievance_sensitive=bool(grievance.sensitive),
            db=session,
        )
    except PermissionError as exc:
        msg = str(exc)
        if any(reason in msg for reason in _NORMALIZED_GRIEVANCE_DENIAL_REASONS):
            raise PermissionError(_GRIEVANCE_NOT_ACCESSIBLE_ERROR) from None
        raise

    idempotency_key = f"tool:{grievance.id}:{trigger_key}"
    existing_for_key = await _find_by_idempotency_key(session, idempotency_key)
    if existing_for_key is not None:
        return {
            "action": "escalate_grievance",
            "grievance_id": str(grievance.id),
            "escalation_id": str(existing_for_key.id),
            "escalation_level": existing_for_key.escalation_level,
            "trigger_key": trigger_key,
            "deduplicated": True,
            "success": True,
        }

    existing = await list_sla_escalations(session, grievance_id=grievance_uuid)
    current_max = max(existing, key=lambda e: e.escalation_level, default=None)
    current_level = current_max.escalation_level if current_max is not None else 0
    if current_level >= MAX_ESCALATION_LEVEL and current_max is not None:
        return {
            "action": "escalate_grievance",
            "grievance_id": str(grievance.id),
            "escalation_id": str(current_max.id),
            "escalation_level": current_max.escalation_level,
            "trigger_key": trigger_key,
            "max_level_reached": True,
            "deduplicated": True,
            "success": True,
        }

    new_level = min(current_level + 1, MAX_ESCALATION_LEVEL)
    reason = inp.reason or f"Escalated via tool ({trigger_key})"

    try:
        if hasattr(session, "begin_nested"):
            async with session.begin_nested():
                escalation = await create_sla_escalation(
                    session,
                    grievance_id=grievance.id,
                    escalation_level=new_level,
                    reason=reason,
                    triggered_by="TOOL",
                    idempotency_key=idempotency_key,
                )
        else:
            escalation = await create_sla_escalation(
                session,
                grievance_id=grievance.id,
                escalation_level=new_level,
                reason=reason,
                triggered_by="TOOL",
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        winner = await _find_by_idempotency_key(session, idempotency_key)
        if winner is not None:
            return {
                "action": "escalate_grievance",
                "grievance_id": str(grievance.id),
                "escalation_id": str(winner.id),
                "escalation_level": winner.escalation_level,
                "trigger_key": trigger_key,
                "deduplicated": True,
                "success": True,
            }
        raise

    audit = await write_audit(
        session,
        actor_type="USER" if inp.actor_id else "AI_SYSTEM",
        actor_id=inp.actor_id,
        action="escalate_grievance",
        entity_type="grievance",
        entity_id=str(grievance.id),
        reason=escalation.reason,
        after_state={"escalation_level": new_level, "trigger_key": trigger_key},
    )
    if commit:
        await session.commit()
    return {
        "action": "escalate_grievance",
        "grievance_id": str(grievance.id),
        "escalation_id": str(escalation.id),
        "escalation_level": new_level,
        "trigger_key": trigger_key,
        "audit_id": str(audit.id) if audit else None,
        "deduplicated": False,
        "success": True,
    }


async def escalate_handler(
    inp: EscalateInput,
    *,
    actor_type: str = "officer",
    db: AsyncSession | None = None,
) -> dict:
    """Persist an SLA escalation record idempotently after server-side authorization."""
    if db is not None:
        return await _run_escalate(db, inp, actor_type=actor_type, commit=False)
    factory = get_session_factory()
    async with factory() as session:
        return await _run_escalate(session, inp, actor_type=actor_type, commit=True)


register_tool(
    name="escalate_grievance",
    input_schema=EscalateInput,
    handler=escalate_handler,
    guard="officer_scope",
)
