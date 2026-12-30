"""Grievance domain service: submission, listing, status updates."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import async_now
from app.core.idempotency import idempotent
from app.models.grievance import Grievance
from app.repositories.grievance import (
    create_grievance,
    get_grievance_by_id,
    get_grievance_by_idempotency_key,
    get_grievance_by_tracking_no,
    list_grievances_for_citizen,
    update_grievance_status,
)
from app.repositories.user import get_citizen_profile
from app.schemas.grievance import GrievanceCreate, StatusUpdateRequest


async def submit_grievance(
    session: AsyncSession,
    *,
    citizen_id: UUID,
    payload: GrievanceCreate,
) -> Grievance:
    """Create a grievance with idempotency protection."""
    from app.core.clock import async_now as _now

    now = await _now()

    async def _create() -> dict:
        # In mock mode, citizen profile may not exist; proceed anyway
        citizen = await get_citizen_profile(session, citizen_id)
        if citizen is None:
            # Create a minimal citizen record for mock mode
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

        existing = await get_grievance_by_idempotency_key(session, payload.idempotency_key)
        if existing is not None:
            return {
                "id": str(existing.id),
                "tracking_no": existing.tracking_no,
                "status": existing.status,
            }

        tracking_no = f"HF-{now.strftime('%Y%m%d')}-{uuid4().hex[:8].upper()}"
        grievance = await create_grievance(
            session,
            tracking_no=tracking_no,
            citizen_id=citizen_id,
            category_id=payload.category_id,
            original_text=payload.original_text,
            normalized_text_en=None,
            original_language=payload.original_language,
            taluka=payload.taluka,
            locality=payload.locality,
            idempotency_key=payload.idempotency_key,
        )
        await session.commit()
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
    return await get_grievance_by_tracking_no(session, result["tracking_no"])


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
    return await list_grievances_for_citizen(session, citizen_id, limit=limit, cursor=cursor)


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
    return await update_grievance_status(
        session,
        grievance,
        new_status=payload.status,
        actor_type=actor_type,
        actor_id=actor_id,
        note=payload.note,
    )
