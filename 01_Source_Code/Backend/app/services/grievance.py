"""Grievance domain service: submission, listing, status updates."""

from __future__ import annotations

import logging
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.idempotency import idempotent
from app.graph.runner import run_grievance_workflow
from app.models.audit import AuditLog
from app.models.grievance import Assignment, Grievance, GrievanceCategory
from app.models.notification import Notification
from app.repositories.grievance import (
    create_grievance,
    get_grievance_by_id,
    get_grievance_by_tracking_no,
    list_grievances_for_citizen,
    update_grievance_status,
)
from app.repositories.review import get_human_review
from app.repositories.user import get_citizen_profile
from app.schemas.grievance import GrievanceCreate, StatusUpdateRequest
from app.services.assignment import create_assignment
from app.services.audit import write_audit
from app.services.notification import create_notification
from app.services.review import create_review_request
from app.services.status import is_valid_transition

# Map extractor category slugs to seeded category master IDs (C001-C010).
CATEGORY_SLUG_TO_ID = {
    "road_repair": "C001",
    "pothole": "C001",
    "road_damage": "C001",
    "water_supply": "C002",
    "water_leak": "C002",
    "pipe_burst": "C002",
    "streetlight_fault": "C003",
    "streetlight": "C003",
    "electricity": "C004",
    "power": "C004",
    "garbage_not_collected": "C004",
    "garbage": "C004",
    "drainage_blockage": "C005",
    "drainage": "C005",
    "public_health_hazard": "C006",
    "health_hazard": "C006",
    "encroachment": "C007",
    "noise_complaint": "C008",
    "noise": "C008",
    "streetlight_pole_damage": "C009",
    "pole_damage": "C009",
    "water_quality_issue": "C010",
    "water_quality": "C010",
    "other": None,
}


def map_category_to_seeded_id(category_id: str | None) -> str | None:
    """Map an extractor category slug to a seeded category master ID."""
    if not category_id:
        return None
    if category_id in CATEGORY_SLUG_TO_ID:
        return CATEGORY_SLUG_TO_ID[category_id]
    # Already looks like a seeded ID (C001-C010) or custom ID
    return category_id


async def resolve_active_category(
    session: AsyncSession, category_id: str | None
) -> GrievanceCategory | None:
    """Resolve a category id to an active Category Master row.

    Returns None when no category id is supplied. Raises ValueError when the
    id is supplied but does not resolve to an active category master record -
    the Category Master is the source of truth for routing, SLA and policy
    flags, so an unknown or inactive category must not be silently accepted.
    """
    if not category_id:
        return None
    result = await session.execute(
        select(GrievanceCategory).where(GrievanceCategory.id == category_id)
    )
    category = result.scalar_one_or_none()
    if category is None:
        raise ValueError(f"unknown_category: {category_id}")
    if not category.is_active:
        raise ValueError(f"category_inactive: {category_id}")
    return category


logger = logging.getLogger(__name__)

_COMPLETED_WORKFLOW_STATES = frozenset({"AUTO_ASSIGNED", "HUMAN_REVIEW_PENDING"})
_RECOVERABLE_WORKFLOW_STATES = frozenset({"PENDING", "FAILED"})


async def _get_grievance_by_key_for_update(
    session: AsyncSession, idempotency_key: str
) -> Grievance | None:
    query = select(Grievance).where(Grievance.idempotency_key == idempotency_key)
    if hasattr(session, "bind") and session.bind is not None:
        query = query.with_for_update()
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def _has_submission_audit(session: AsyncSession, grievance_id: UUID) -> bool:
    result = await session.execute(
        select(AuditLog).where(
            AuditLog.action == "submit_grievance",
            AuditLog.entity_type == "grievance",
            AuditLog.entity_id == str(grievance_id),
        )
    )
    return result.scalar_one_or_none() is not None


async def _has_submission_notification(
    session: AsyncSession, grievance_id: UUID, recipient_profile_id: UUID
) -> bool:
    result = await session.execute(
        select(Notification).where(
            Notification.grievance_id == grievance_id,
            Notification.event_type == "GRIEVANCE_SUBMITTED",
            Notification.recipient_profile_id == recipient_profile_id,
        )
    )
    return result.scalar_one_or_none() is not None


async def submit_grievance(
    session: AsyncSession,
    *,
    citizen_id: UUID,
    payload: GrievanceCreate,
    run_graph: bool = True,
    initial_sensitive: bool = False,
) -> Grievance:
    """Create or resume a grievance durably with idempotency protection.

    Uses ``Grievance.workflow_state`` (``PENDING``, ``PROCESSING``, ``FAILED``,
    ``AUTO_ASSIGNED``, ``HUMAN_REVIEW_PENDING``) so no DB transaction stays open
    during LLM/workflow calls and incomplete submissions recover cleanly on retry
    without duplicating grievances, assignments, reviews, audits, or notifications.
    """

    async def _create() -> dict:
        from app.core.clock import async_now as _now

        now = await _now(session=session)

        citizen = await get_citizen_profile(session, citizen_id)
        if citizen is None:
            raise ValueError("citizen_profile_not_found")
        if not citizen.phone_e164 or not citizen.phone_e164.strip():
            raise ValueError("citizen_phone_not_verified")
        if citizen.phone_verified_at is None:
            raise ValueError("citizen_phone_not_verified")

        if not payload.original_text or not payload.original_text.strip():
            raise ValueError("original_text_required")

        category_id = map_category_to_seeded_id(payload.category_id)
        if not category_id:
            raise ValueError("category_id_required")

        category = await resolve_active_category(session, category_id)

        existing = await _get_grievance_by_key_for_update(session, payload.idempotency_key)
        grievance: Grievance | None = existing

        if grievance is not None:
            if grievance.citizen_id != citizen.id:
                raise PermissionError("authorization_denied: cross_citizen_access_denied")
            if grievance.workflow_state in _COMPLETED_WORKFLOW_STATES or not run_graph:
                return {
                    "id": str(grievance.id),
                    "tracking_no": grievance.tracking_no,
                    "status": grievance.status,
                    "workflow_state": grievance.workflow_state,
                }
            if grievance.workflow_state == "PROCESSING":
                return {
                    "id": str(grievance.id),
                    "tracking_no": grievance.tracking_no,
                    "status": grievance.status,
                    "workflow_state": grievance.workflow_state,
                }
            if grievance.workflow_state in _RECOVERABLE_WORKFLOW_STATES:
                grievance.workflow_state = "PROCESSING"
                await session.commit()
                await session.refresh(grievance)
        else:
            tracking_no = f"HF-{now.strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
            try:
                grievance = await create_grievance(
                    session,
                    tracking_no=tracking_no,
                    citizen_id=citizen.id,
                    category_id=category_id,
                    original_text=payload.original_text.strip(),
                    normalized_text_en=None,
                    original_language=payload.original_language,
                    taluka=payload.taluka,
                    locality=payload.locality,
                    idempotency_key=payload.idempotency_key,
                    sensitive=bool(initial_sensitive or category.sensitive),
                    identity_hiding=bool(category.identity_hiding),
                )
                grievance.workflow_state = "PROCESSING" if run_graph else "PENDING"
                if category.sla_days is not None:
                    grievance.sla_days = int(category.sla_days)
                await session.commit()
                await session.refresh(grievance)
            except IntegrityError:
                await session.rollback()
                winner = await _get_grievance_by_key_for_update(session, payload.idempotency_key)
                if winner is None:
                    raise
                if winner.citizen_id != citizen.id:
                    raise PermissionError("authorization_denied: cross_citizen_access_denied") from None
                return {
                    "id": str(winner.id),
                    "tracking_no": winner.tracking_no,
                    "status": winner.status,
                    "workflow_state": winner.workflow_state,
                }

        if run_graph:
            grievance_id = grievance.id
            try:
                graph_input: dict = {
                    "grievance_id": str(grievance_id),
                    "citizen_id": str(citizen.id),
                    "original_text": payload.original_text,
                    "original_language": payload.original_language or "en",
                    "normalized_text_en": "",
                    "category_id": category_id,
                    "location": {
                        "taluka": payload.taluka,
                        "locality": payload.locality,
                    },
                    "sensitive": bool(grievance.sensitive),
                    "keyword_sensitive": False,
                    "model_sensitive_signal": False,
                    "llm_calls_used": 0,
                    "identity_hiding": bool(grievance.identity_hiding),
                    "policy_route": "",
                    "embedding_ref": None,
                    "retrieved_cases": [],
                    "duplicate_candidates": [],
                    "priority_result": {},
                    "sla_result": {},
                    "human_review_id": None,
                    "action_results": [],
                    "warnings": [],
                    "trace_id": None,
                    "policy_version": "V1",
                    "missing_answers": [],
                    "injection_flags": [],
                    "sentiment": None,
                    "ai_summary": None,
                }

                # Executed outside any uncommitted DB write transaction.
                graph_output = await run_grievance_workflow(graph_input)

                route = graph_output.get("policy_route", "AUTO_ASSIGN")
                if graph_output.get("sensitive"):
                    # One-way sensitivity ratchet: never downgrade sensitive=True
                    grievance.sensitive = True
                if graph_output.get("identity_hiding"):
                    grievance.identity_hiding = True

                if (
                    graph_output.get("injection_flagged")
                    or route in ("SENSITIVE_REVIEW", "HUMAN_REVIEW")
                    or not graph_output.get("department_id")
                ):
                    target_status = "IN_REVIEW"
                    target_workflow_state = "HUMAN_REVIEW_PENDING"
                    existing_review = await get_human_review(session, grievance.id)
                    if existing_review is None:
                        review_type = (
                            "SENSITIVE_REVIEW"
                            if route == "SENSITIVE_REVIEW" or grievance.sensitive
                            else "HUMAN_REVIEW"
                        )
                        await create_review_request(
                            session,
                            grievance_id=grievance.id,
                            review_type=review_type,
                            reason=f"Workflow routed to {route}",
                            requested_by_type="AI_SYSTEM",
                        )
                else:
                    target_status = "ASSIGNED"
                    target_workflow_state = "AUTO_ASSIGNED"

                if graph_output.get("department_id"):
                    grievance.current_department_id = UUID(str(graph_output["department_id"]))
                    if route not in ("SENSITIVE_REVIEW", "HUMAN_REVIEW"):
                        existing_assign = (
                            await session.execute(
                                select(Assignment).where(
                                    Assignment.grievance_id == grievance.id,
                                    Assignment.is_active.is_(True),
                                )
                            )
                        ).scalar_one_or_none()
                        if existing_assign is None:
                            await create_assignment(
                                session,
                                grievance_id=grievance.id,
                                department_id=grievance.current_department_id,
                                assigned_by_type="AI_SYSTEM",
                                reason=f"Auto-assigned by workflow ({route})",
                            )

                if graph_output.get("normalized_text_en"):
                    grievance.normalized_text_en = graph_output["normalized_text_en"]
                if graph_output.get("sentiment"):
                    grievance.sentiment = graph_output["sentiment"]
                if graph_output.get("ai_summary"):
                    grievance.ai_summary = graph_output["ai_summary"]

                priority_result = graph_output.get("priority_result", {})
                if priority_result.get("priority"):
                    grievance.priority = priority_result["priority"]
                if priority_result.get("priority_score") is not None:
                    grievance.priority_score = priority_result["priority_score"]

                sla_result = graph_output.get("sla_result", {})
                if sla_result.get("sla_days") is not None:
                    grievance.sla_days = int(sla_result["sla_days"])
                sla_due_raw = sla_result.get("sla_due_at")
                if sla_due_raw:
                    from datetime import datetime

                    grievance.sla_due_at = (
                        datetime.fromisoformat(sla_due_raw)
                        if isinstance(sla_due_raw, str)
                        else sla_due_raw
                    )

                for action in graph_output.get("action_results", []):
                    await write_audit(
                        session,
                        actor_type=action.get("actor_type", "AI_SYSTEM"),
                        action=action.get("action", "unknown"),
                        entity_type="grievance",
                        entity_id=str(grievance.id),
                        actor_id=action.get("actor_id"),
                        reason=action.get("reason", "graph action"),
                        model_name=action.get("model_name"),
                        confidence=action.get("confidence"),
                    )

                if not await _has_submission_audit(session, grievance.id):
                    await write_audit(
                        session,
                        actor_type="USER",
                        actor_id=str(citizen.profile_id),
                        action="submit_grievance",
                        entity_type="grievance",
                        entity_id=str(grievance.id),
                        after_state={
                            "status": target_status,
                            "workflow_state": target_workflow_state,
                            "sensitive": bool(grievance.sensitive),
                        },
                        reason="Citizen submitted grievance",
                    )

                if not await _has_submission_notification(
                    session, grievance.id, citizen.profile_id
                ):
                    await create_notification(
                        session,
                        recipient_profile_id=citizen.profile_id,
                        grievance_id=grievance.id,
                        event_type="GRIEVANCE_SUBMITTED",
                        title=f"Grievance {grievance.tracking_no} received",
                        body=f"Your grievance has been recorded with status {target_status}.",
                        payload={
                            "tracking_no": grievance.tracking_no,
                            "status": target_status,
                        },
                    )

                grievance.status = target_status
                grievance.workflow_state = target_workflow_state
                await session.commit()
                await session.refresh(grievance)
            except Exception:
                await session.rollback()
                try:
                    failed_row = await get_grievance_by_id(session, grievance_id)
                    if failed_row is not None:
                        failed_row.workflow_state = "FAILED"
                        await session.commit()
                except Exception as mark_exc:  # noqa: BLE001 - never mask original failure
                    logger.warning(
                        "Failed to mark grievance %s workflow_state=FAILED: %s",
                        grievance_id,
                        mark_exc,
                    )
                raise

        return {
            "id": str(grievance.id),
            "tracking_no": grievance.tracking_no,
            "status": grievance.status,
            "workflow_state": grievance.workflow_state,
        }

    existing_precheck = await _get_grievance_by_key_for_update(session, payload.idempotency_key)
    if existing_precheck is not None:
        if existing_precheck.citizen_id != citizen_id:
            raise PermissionError("authorization_denied: cross_citizen_access_denied")
        if existing_precheck.workflow_state == "PROCESSING":
            return existing_precheck

    result = await idempotent(
        scope="grievance:create",
        key=payload.idempotency_key,
        run=_create,
    )
    if isinstance(result, dict):
        inner = result.get("result", result)
        tracking_no = inner.tracking_no if hasattr(inner, "tracking_no") else inner.get("tracking_no")
    else:
        tracking_no = result.tracking_no
    return await get_grievance_by_tracking_no(session, tracking_no)


async def get_grievance_detail(
    session: AsyncSession,
    grievance_id: UUID,
) -> Grievance | None:
    return await get_grievance_by_id(session, grievance_id)


async def list_citizen_grievances(
    session: AsyncSession,
    citizen_id: UUID,
    *,
    limit: int = 20,
    cursor: str | None = None,
):
    return await list_grievances_for_citizen(
        session, citizen_id, limit=limit, cursor=cursor
    )


async def update_status(
    session: AsyncSession,
    grievance_id: UUID,
    *,
    payload: StatusUpdateRequest,
    actor_type: str,
    actor_id: UUID | None = None,
) -> Grievance | None:
    grievance = await get_grievance_by_id(session, grievance_id)
    if grievance is None:
        return None
    previous_status = grievance.status
    if not is_valid_transition(previous_status, payload.status):
        raise ValueError(f"invalid_transition: {previous_status} -> {payload.status}")
    # PS critical rule: a sensitive grievance must never be auto-closed.
    if grievance.sensitive and payload.status in {"RESOLVED", "CLOSED"}:
        raise ValueError("sensitive_cannot_be_closed")
    updated = await update_grievance_status(
        session,
        grievance,
        new_status=payload.status,
        actor_type=actor_type,
        actor_id=actor_id,
        note=payload.note,
    )
    await write_audit(
        session,
        actor_type=actor_type,
        actor_id=str(actor_id) if actor_id else None,
        action="update_grievance_status",
        entity_type="grievance",
        entity_id=str(grievance.id),
        before_state={"status": previous_status},
        after_state={"status": payload.status},
        reason=payload.note or f"Status updated {previous_status} -> {payload.status}",
    )
    citizen = await get_citizen_profile(session, grievance.citizen_id)
    recipient_profile_id = citizen.profile_id if citizen is not None else grievance.citizen_id
    body = f"Status changed from {previous_status} to {payload.status}."
    if not grievance.sensitive and payload.note:
        body = f"{body} Note: {payload.note}"
    await create_notification(
        session,
        recipient_profile_id=recipient_profile_id,
        grievance_id=grievance.id,
        event_type="GRIEVANCE_STATUS_UPDATED",
        title=f"Grievance {grievance.tracking_no} status updated",
        body=body,
        payload={
            "tracking_no": grievance.tracking_no,
            "from_status": previous_status,
            "to_status": payload.status,
        },
    )
    return updated
