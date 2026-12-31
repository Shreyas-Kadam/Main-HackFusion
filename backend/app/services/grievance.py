"""Grievance domain service: submission, listing, status updates."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.idempotency import idempotent
from app.graph.runner import run_grievance_workflow
from app.models.grievance import Grievance, GrievanceCategory
from app.repositories.grievance import (
    create_grievance,
    get_grievance_by_id,
    get_grievance_by_idempotency_key,
    get_grievance_by_tracking_no,
    list_grievances_for_citizen,
    update_grievance_status,
)
from app.repositories.review import get_human_review
from app.repositories.user import get_citizen_profile, get_profile_by_id
from app.schemas.grievance import GrievanceCreate, StatusUpdateRequest
from app.services.assignment import create_assignment
from app.services.audit import write_audit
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


async def submit_grievance(
    session: AsyncSession,
    *,
    citizen_id: UUID,
    payload: GrievanceCreate,
    run_graph: bool = True,
    initial_sensitive: bool = False,
) -> Grievance:
    """Create a grievance with idempotency protection and run the graph."""

    async def _create() -> dict:
        from app.core.clock import async_now as _now

        now = await _now(session=session)

        citizen = await get_citizen_profile(session, citizen_id)
        if citizen is None:
            from app.models.user import CitizenProfile, Profile

            profile = await get_profile_by_id(session, citizen_id)
            if profile is None:
                profile = Profile(
                    id=citizen_id,
                    email="citizen@example.com",
                    display_name="Demo Citizen",
                    role="citizen",
                )
                session.add(profile)
                await session.flush()
            citizen = CitizenProfile(
                id=citizen_id,
                profile_id=citizen_id,
                phone_e164="+919999999999",
                phone_verified_at=now,
            )
            session.add(citizen)
            await session.flush()

        existing = await get_grievance_by_idempotency_key(
            session, payload.idempotency_key
        )
        if existing is not None:
            return {
                "id": str(existing.id),
                "tracking_no": existing.tracking_no,
                "status": existing.status,
            }

        # Reject blank / whitespace-only complaints: low-information submissions
        # must not be registered as grievances.
        if not payload.original_text or not payload.original_text.strip():
            raise ValueError("original_text_required")

        category_id = map_category_to_seeded_id(payload.category_id)
        if not category_id:
            raise ValueError("category_id_required")

        # Category Master is the source of truth: an unknown or inactive
        # category must not be silently accepted.
        category = await resolve_active_category(session, category_id)

        tracking_no = (
            f"HF-{now.strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
        )
        grievance = await create_grievance(
            session,
            tracking_no=tracking_no,
            citizen_id=citizen_id,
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
        await session.commit()
        await session.refresh(grievance)

        # Seed SLA from the Category Master (ground truth) before the graph runs.
        if category.sla_days is not None:
            grievance.sla_days = int(category.sla_days)

        if run_graph:
            graph_input: dict = {
                "grievance_id": str(grievance.id),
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
                grievance.status = "IN_REVIEW"
                grievance.workflow_state = "HUMAN_REVIEW_PENDING"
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
                grievance.status = "ASSIGNED"
                grievance.workflow_state = "AUTO_ASSIGNED"

            if graph_output.get("department_id"):
                grievance.current_department_id = UUID(str(graph_output["department_id"]))
                if route not in ("SENSITIVE_REVIEW", "HUMAN_REVIEW"):
                    from sqlalchemy import select

                    from app.models.grievance import Assignment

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

            await session.commit()
            await session.refresh(grievance)

        return {
            "id": str(grievance.id),
            "tracking_no": grievance.tracking_no,
            "status": grievance.status,
        }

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
    if not is_valid_transition(grievance.status, payload.status):
        raise ValueError(f"invalid_transition: {grievance.status} -> {payload.status}")
    # PS critical rule: a sensitive grievance must never be auto-closed.
    if grievance.sensitive and payload.status in {"RESOLVED", "CLOSED"}:
        raise ValueError("sensitive_cannot_be_closed")
    return await update_grievance_status(
        session,
        grievance,
        new_status=payload.status,
        actor_type=actor_type,
        actor_id=actor_id,
        note=payload.note,
    )
