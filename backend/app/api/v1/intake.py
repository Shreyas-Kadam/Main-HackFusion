"""Intake session API routes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_profile, get_db, get_settings_dependency
from app.config.settings import Settings
from app.models.user import Profile
from app.repositories.user import get_citizen_profile
from app.schemas.common import envelope
from app.services.intake import (
    confirm_intake_session,
    create_intake_session_service,
    list_citizen_intake_sessions,
    process_intake_message,
)

router = APIRouter(tags=["intake"])


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_intake_session(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    _settings: Annotated[Settings, Depends(get_settings_dependency)],
):
    """Create a draft intake session for the current citizen."""
    intake = await create_intake_session_service(
        db,
        citizen_id=profile.id,
    )
    await db.commit()
    return envelope(
        data={
            "session_id": str(intake.id),
            "status": intake.status,
            "language": intake.language,
        }
    )


@router.post("/sessions/{session_id}/messages")
async def send_intake_message(
    session_id: UUID,
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Send a chat turn in an intake session."""
    text = body.get("text", "")
    language = body.get("language", "en")
    output = await process_intake_message(
        db,
        intake_id=session_id,
        citizen_id=profile.id,
        text=text,
        language=language,
    )
    return envelope(data=output)


@router.post("/sessions/{session_id}/confirm")
async def confirm_intake(
    session_id: UUID,
    body: dict,
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Confirm an intake session and create a grievance."""
    idempotency_key = body.get("idempotency_key")
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="idempotency_key_required",
        )
    result = await confirm_intake_session(
        db,
        intake_id=session_id,
        citizen_id=profile.id,
        idempotency_key=idempotency_key,
        category_id=body.get("category_id"),
        taluka=body.get("taluka"),
        locality=body.get("locality"),
        original_text=body.get("original_text"),
    )
    return envelope(data=result)


@router.get("/sessions")
async def list_intake_sessions(
    profile: Annotated[Profile, Depends(get_current_profile)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None),
):
    """List the current citizen's intake sessions (drafts)."""
    citizen = await get_citizen_profile(db, profile.id)
    if citizen is None:
        return envelope(data={"items": [], "next_cursor": None, "has_more": False})
    items, has_more = await list_citizen_intake_sessions(
        db, citizen.id, limit=limit, cursor=cursor
    )
    return envelope(
        data={
            "items": [
                {
                    "session_id": str(s.id),
                    "status": s.status,
                    "language": s.language,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in items
            ],
            "next_cursor": items[-1].created_at.isoformat() if items and has_more else None,
            "has_more": has_more,
        }
    )


@router.post("/transcribe")
async def transcribe_audio():
    """Transcribe voice audio (Groq Whisper)."""

    # The actual audio handling would need multipart upload; this is a stub
    # that returns the mock transcript. Real implementation accepts audio file.
    return {
        "transcript": "",
        "detected_language": "en",
        "message": "Upload audio file to transcribe. Mock mode returns sample transcript.",
    }
