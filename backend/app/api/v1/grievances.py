"""Grievance API routes: create, list, detail, status update, timeline."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_settings_dependency, get_current_profile
from app.graph.runner import run_grievance_workflow
from app.models.grievance import Grievance
from app.models.user import Profile
from app.repositories.grievance import (
    create_grievance,
    get_grievance_by_id,
    get_grievance_by_idempotency_key,
    get_grievance_by_tracking_no,
    list_grievances_for_citizen,
    update_grievance_status,
)
from app.repositories.user import get_citizen_profile
from app.schemas.common import envelope
from app.schemas.grievance import (
    AssignmentRequest,
    GrievanceCreate,
    GrievanceDetail,
    GrievanceSummary,
    StatusUpdateRequest,
)
from app.services.grievance import submit_grievance as svc_submit_grievance
from app.services.grievance import update_status as svc_update_status

router = APIRouter(tags=["grievances"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_grievance(
    payload: GrievanceCreate,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
    _settings=Depends(get_settings_dependency),
):
    """Submit a confirmed grievance with idempotency key.

    Runs the full LangGraph workflow: prescreen → intake → policy → RAG →
    duplicate → SLA → policy gate → action/human review → audit/notify.
    """
    # Idempotency: check if this key was already used
    existing = await get_grievance_by_idempotency_key(db, payload.idempotency_key)
    if existing is not None:
        return envelope(
            data={
                "id": str(existing.id),
                "tracking_no": existing.tracking_no,
                "status": existing.status,
                "message": "duplicate submission — returned existing grievance",
            },
        )

    # Resolve citizen profile
    citizen = await get_citizen_profile(db, profile.id)
    if citizen is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="citizen_profile_not_found",
        )

    # Create the grievance record first (PENDING workflow)
    from app.core.clock import async_now

    now = await async_now()
    tracking_no = f"HF-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"

    grievance = await create_grievance(
        db,
        tracking_no=tracking_no,
        citizen_id=citizen.id,
        category_id=payload.category_id,
        original_text=payload.original_text,
        normalized_text_en=None,
        original_language=payload.original_language,
        taluka=payload.taluka,
        locality=payload.locality,
        idempotency_key=payload.idempotency_key,
        sensitive=False,
        identity_hiding=False,
    )
    await db.commit()

    # Run the graph workflow
    graph_input: dict = {
        "grievance_id": str(grievance.id),
        "citizen_id": str(citizen.id),
        "original_text": payload.original_text,
        "original_language": payload.original_language or "en",
        "normalized_text_en": "",
        "category_id": payload.category_id,
        "location": {"taluka": payload.taluka, "locality": payload.locality},
        "sensitive": False,
        "keyword_sensitive": False,
        "model_sensitive_signal": False,
        "llm_calls_used": 0,
        "identity_hiding": False,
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

    # Apply graph results to the grievance
    route = graph_output.get("policy_route", "AUTO_ASSIGN")
    if route in ("SENSITIVE_REVIEW", "HUMAN_REVIEW"):
        grievance.status = "IN_REVIEW"
        grievance.workflow_state = "HUMAN_REVIEW_PENDING"
    else:
        grievance.status = "ASSIGNED"
        grievance.workflow_state = "AUTO_ASSIGNED"

    # Set category and SLA from policy
    if graph_output.get("department_id"):
        grievance.current_department_id = graph_output["department_id"]

    # Merge priority/SLA results
    priority_result = graph_output.get("priority_result", {})
    if priority_result.get("priority"):
        grievance.priority = priority_result["priority"]
    if priority_result.get("priority_score") is not None:
        grievance.priority_score = priority_result["priority_score"]

    sla_result = graph_output.get("sla_result", {})
    # SLA due date already set at creation; could be overridden here

    # Record action results
    for action in graph_output.get("action_results", []):
        from app.services.audit import write_audit

        await write_audit(
            db,
            actor_type=action.get("actor_type", "AI_SYSTEM"),
            action=action.get("action", "unknown"),
            entity_type="grievance",
            entity_id=str(grievance.id),
            actor_id=action.get("actor_id"),
            reason=action.get("reason", "graph action"),
            model_name=action.get("model_name"),
            confidence=action.get("confidence"),
        )

    await db.commit()
    await db.refresh(grievance)

    return envelope(
        data=GrievanceDetail.model_validate(grievance),
        request_id="req_grievance_create",
    )


@router.get("")
async def list_grievances(
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List the current citizen's grievances with cursor pagination."""
    citizen = await get_citizen_profile(db, profile.id)
    if citizen is None:
        return envelope(data={"items": [], "next_cursor": None, "has_more": False})

    items, has_more = await list_grievances_for_citizen(
        db,
        citizen.id,
        limit=limit,
        cursor=cursor,
    )
    next_cursor = items[-1].submitted_at.isoformat() if items and has_more else None
    return envelope(
        data={
            "items": [GrievanceSummary.model_validate(i) for i in items],
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
    )


@router.get("/{grievance_id}", response_model=None)
async def get_grievance(
    grievance_id: UUID,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Get a single grievance by ID."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    # Access control: citizen can only see their own
    citizen = await get_citizen_profile(db, profile.id)
    if profile.role == "citizen" and citizen and grievance.citizen_id != citizen.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="not_your_grievance",
        )

    return envelope(data=GrievanceDetail.model_validate(grievance))


@router.get("/{grievance_id}/timeline")
async def get_grievance_timeline(
    grievance_id: UUID,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Get the status timeline for a grievance."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    from sqlalchemy import desc, select
    from app.models.grievance import GrievanceStatusHistory

    result = await db.execute(
        select(GrievanceStatusHistory)
        .where(GrievanceStatusHistory.grievance_id == grievance_id)
        .order_by(desc(GrievanceStatusHistory.created_at))
    )
    history = result.scalars().all()

    return envelope(
        data={
            "grievance_id": str(grievance_id),
            "tracking_no": grievance.tracking_no,
            "timeline": [
                {
                    "from_status": h.from_status,
                    "to_status": h.to_status,
                    "actor_type": h.actor_type,
                    "note": h.note,
                    "created_at": h.created_at.isoformat() if h.created_at else None,
                }
                for h in history
            ],
        },
    )


@router.patch("/{grievance_id}/status")
async def patch_grievance_status(
    grievance_id: UUID,
    payload: StatusUpdateRequest,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Update a grievance status (officer/admin scoped)."""
    grievance = await svc_update_status(
        db,
        grievance_id,
        payload=payload,
        actor_type="USER",
        actor_id=profile.id,
    )
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await db.commit()
    return envelope(data=GrievanceDetail.model_validate(grievance))


@router.post("/{grievance_id}/assign")
async def assign_grievance(
    grievance_id: UUID,
    payload: AssignmentRequest,
    profile: Profile = Depends(get_current_profile),
    db: AsyncSession = Depends(get_db),
):
    """Assign a grievance to a department/officer."""
    grievance = await get_grievance_by_id(db, grievance_id)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")

    grievance.current_department_id = payload.department_id
    grievance.current_officer_id = payload.officer_id
    await update_grievance_status(
        db,
        grievance,
        new_status=grievance.status,
        actor_type="USER",
        actor_id=profile.id,
        note=payload.reason or "assigned",
    )
    await db.commit()
    return envelope(data=GrievanceDetail.model_validate(grievance))
