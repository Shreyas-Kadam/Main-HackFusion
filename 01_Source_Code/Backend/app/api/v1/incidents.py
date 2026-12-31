"""Incident API routes: list incidents, link/unlink grievances."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.api.v1.grievances import _ensure_grievance_access
from app.models.grievance import Grievance
from app.models.incident import Incident
from app.models.user import Profile
from app.repositories.grievance import get_grievance_by_id
from app.repositories.incident import get_incident
from app.schemas.common import envelope
from app.services.audit import write_audit

router = APIRouter(tags=["incidents"])


def _parse_uuid(raw: str | None, detail: str) -> UUID:
    try:
        return UUID(str(raw))
    except (ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.get("")
async def list_incidents(
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List duplicate incident groups (officer/admin only)."""
    query = select(Incident).order_by(desc(Incident.created_at))
    if cursor:
        query = query.where(Incident.created_at < datetime.fromisoformat(cursor))
    query = query.limit(limit + 1)
    result = await db.execute(query)
    rows = list(result.scalars().all())
    has_more = len(rows) > limit
    if has_more:
        rows = rows[:limit]
    return envelope(
        data={
            "items": [
                {
                    "incident_id": str(i.id),
                    "title": i.title,
                    "category_id": i.category_id,
                    "taluka": i.taluka,
                    "locality": i.locality,
                    "status": i.status,
                    "grievance_count": i.grievance_count,
                    "created_at": i.created_at.isoformat() if i.created_at else None,
                }
                for i in rows
            ],
            "next_cursor": rows[-1].created_at.isoformat() if rows and has_more else None,
            "has_more": has_more,
        }
    )


@router.post("/{incident_id}/link")
async def link_grievance(
    incident_id: str,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    body: Annotated[dict | None, Body()] = None,
):
    """Link a grievance to an incident group without deleting or merging records."""
    inc_uuid = _parse_uuid(incident_id, "invalid_incident_id")
    incident = await get_incident(db, inc_uuid)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident_not_found")

    grievance_id = (body or {}).get("grievance_id")
    if not grievance_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id_required",
        )
    g_uuid = _parse_uuid(grievance_id, "invalid_grievance_id")
    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    grievance.incident_id = inc_uuid
    linked = (
        await db.execute(select(Grievance).where(Grievance.incident_id == inc_uuid))
    ).scalars().all()
    incident.grievance_count = len(linked)
    db.add(grievance)
    db.add(incident)
    await write_audit(
        db,
        actor_type="USER",
        actor_id=str(profile.id),
        action="link_incident",
        entity_type="grievance",
        entity_id=str(g_uuid),
        reason=f"linked to incident {inc_uuid}",
    )
    await db.commit()
    return envelope(
        data={
            "incident_id": str(inc_uuid),
            "grievance_id": str(g_uuid),
            "linked": True,
            "grievance_count": incident.grievance_count,
        }
    )


@router.post("/{incident_id}/unlink")
async def unlink_grievance(
    incident_id: str,
    profile: Annotated[Profile, Depends(require_role(["officer", "admin"]))],
    db: Annotated[AsyncSession, Depends(get_db)],
    body: Annotated[dict | None, Body()] = None,
):
    """Unlink a grievance from an incident group."""
    inc_uuid = _parse_uuid(incident_id, "invalid_incident_id")
    incident = await get_incident(db, inc_uuid)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident_not_found")

    grievance_id = (body or {}).get("grievance_id")
    if not grievance_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="grievance_id_required",
        )
    g_uuid = _parse_uuid(grievance_id, "invalid_grievance_id")
    grievance = await get_grievance_by_id(db, g_uuid)
    if grievance is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="grievance_not_found")
    await _ensure_grievance_access(db, grievance, profile, require_write=True)

    was_linked = grievance.incident_id == inc_uuid
    if was_linked:
        grievance.incident_id = None
        db.add(grievance)
        await db.flush()

    linked = (
        await db.execute(select(Grievance).where(Grievance.incident_id == inc_uuid))
    ).scalars().all()
    incident.grievance_count = len(linked)
    db.add(incident)
    if was_linked:
        await write_audit(
            db,
            actor_type="USER",
            actor_id=str(profile.id),
            action="unlink_incident",
            entity_type="grievance",
            entity_id=str(g_uuid),
            reason=f"unlinked from incident {inc_uuid}",
        )
    await db.commit()
    return envelope(
        data={
            "incident_id": str(inc_uuid),
            "grievance_id": str(g_uuid),
            "linked": False,
            "was_linked": was_linked,
            "grievance_count": incident.grievance_count,
        }
    )
