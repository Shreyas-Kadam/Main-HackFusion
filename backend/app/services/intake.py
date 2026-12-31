"""Intake session domain service: drafts, clarification, confirmation."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.idempotency import get_stored_result, idempotent
from app.graph.runner import run_intake_turn
from app.models.intake import IntakeSession
from app.repositories.intake import (
    create_intake_session,
    get_intake_session,
    list_intake_sessions_for_citizen,
    mark_intake_confirmed,
    update_intake_draft,
)
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance


async def create_intake_session_service(
    session: AsyncSession,
    *,
    citizen_id: UUID,
    language: str | None = None,
) -> IntakeSession:
    """Create a new draft intake session for a citizen."""
    return await create_intake_session(
        session,
        citizen_id=citizen_id,
        language=language or "en",
    )


async def process_intake_message(
    session: AsyncSession,
    *,
    intake_id: UUID,
    citizen_id: UUID,
    text: str,
    language: str = "en",
) -> dict:
    """Process one conversational intake turn through the graph.

    Returns the intake output: language, English text, category candidate,
    location, sensitivity signal, missing fields, etc.
    """
    intake = await get_intake_session(session, intake_id)
    if intake is None:
        raise ValueError("intake_session_not_found")
    if intake.citizen_id != citizen_id:
        raise ValueError("not_your_intake_session")

    output = await run_intake_turn(
        {
            "text": text,
            "language": language,
            "intake_id": str(intake_id),
        }
    )

    draft_payload = dict(intake.draft_payload or {})
    draft_payload["extracted"] = output
    draft_payload["raw_text"] = text
    draft_payload["language"] = language

    await update_intake_draft(
        session,
        intake_id,
        draft_payload=draft_payload,
        raw_text=text,
        transcript_text=text,
        language=language,
    )
    await session.commit()

    return output


async def confirm_intake_session(
    session: AsyncSession,
    *,
    intake_id: UUID,
    citizen_id: UUID,
    idempotency_key: str,
    category_id: str | None = None,
    taluka: str | None = None,
    locality: str | None = None,
    original_text: str | None = None,
) -> dict:
    """Confirm an intake session and create a grievance.

    Uses idempotency key so retries return the same grievance.
    Accepts the citizen's edited category_id, taluka, locality and text.
    """
    intake = await get_intake_session(session, intake_id)
    if intake is None:
        raise ValueError("intake_session_not_found")
    if intake.citizen_id != citizen_id:
        raise ValueError("not_your_intake_session")

    if intake.status == "CONFIRMED":
        cached = await get_stored_result("intake:confirm", idempotency_key)
        if cached is not None and str(intake.grievance_id) == cached.get("id"):
            return cached
        raise ValueError("intake_not_in_draft")

    if intake.status != "DRAFT":
        raise ValueError("intake_not_in_draft")

    extracted = intake.draft_payload.get("extracted", {})
    extracted_location = extracted.get("location", {}) if isinstance(extracted, dict) else {}
    draft_sensitive = bool(
        isinstance(extracted, dict)
        and (
            extracted.get("sensitive")
            or extracted.get("keyword_sensitive")
            or extracted.get("sensitivity_signal")
        )
    )

    text = original_text or intake.raw_text or intake.transcript_text or ""

    # Reject blank / whitespace-only complaints on confirm.
    if not text or not text.strip():
        raise ValueError("original_text_required")

    # Enforce intake missing_fields only when a real extraction ran.  The
    # prescreen manual-form path sets a generic placeholder
    # (["category_id", "location"]) and must not block a confirmed submission.
    extracted = intake.draft_payload.get("extracted", {})
    manual_form_required = bool(
        isinstance(extracted, dict) and extracted.get("manual_form_required")
    )
    if not manual_form_required and isinstance(extracted, dict):
        missing_fields = extracted.get("missing_fields", []) or []
        supplied = {
            "category_id": category_id is not None,
            "taluka": taluka is not None,
            "locality": locality is not None,
            "original_text": original_text is not None,
        }
        # A supplied taluka or locality satisfies a generic "location" need.
        location_supplied = supplied["taluka"] or supplied["locality"]
        still_missing = []
        for field in missing_fields:
            if field == "location":
                if not location_supplied:
                    still_missing.append(field)
            elif not supplied.get(field, False):
                still_missing.append(field)
        if still_missing:
            raise ValueError(
                "missing_required_fields: " + ",".join(sorted(set(still_missing)))
            )

    payload = GrievanceCreate(
        idempotency_key=idempotency_key,
        category_id=category_id if category_id is not None else extracted.get("category_id"),
        original_text=text.strip(),
        original_language=intake.language or "en",
        taluka=taluka if taluka is not None else extracted_location.get("taluka"),
        locality=locality if locality is not None else extracted_location.get("locality"),
    )

    async def _create() -> dict:
        grievance = await submit_grievance(
            session,
            citizen_id=citizen_id,
            payload=payload,
            initial_sensitive=draft_sensitive,
        )
        await mark_intake_confirmed(session, intake_id, grievance.id)
        await session.commit()
        return {
            "id": str(grievance.id),
            "tracking_no": grievance.tracking_no,
            "status": grievance.status,
        }

    result = await idempotent(
        scope="intake:confirm",
        key=idempotency_key,
        run=_create,
    )
    return result


async def list_citizen_intake_sessions(
    session: AsyncSession,
    citizen_id: UUID,
    *,
    limit: int = 20,
    cursor: str | None = None,
):
    """List a citizen's unfinished intake sessions (drafts)."""
    return await list_intake_sessions_for_citizen(
        session, citizen_id, limit=limit, cursor=cursor
    )
