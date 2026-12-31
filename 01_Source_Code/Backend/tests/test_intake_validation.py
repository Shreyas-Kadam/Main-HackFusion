"""Intake validation tests: grievances must not be registered with low or
incorrect information, and sensitive cases must never be closed.

Covers the problem-statement requirement that the Category Master is the
source of truth and that sensitive cases never auto-close.

Rejection tests run through the API (they short-circuit before the graph).
Positive tests call the service layer with ``run_graph=False`` to avoid the
flaky langgraph/meteorgraph native-DLL import issue in this environment.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api.deps import get_db
from app.main import create_app
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.schemas.grievance import GrievanceCreate, StatusUpdateRequest
from app.services.grievance import submit_grievance, update_status

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_validation_app_db(isolated_test_environment):
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


citizen_h = {"Authorization": "Bearer mock-dev-token"}


def _create_grievance(payload: dict):
    return client.post("/api/v1/grievances", headers=citizen_h, json=payload)


# ---------------------------------------------------------------------------
# API-level rejection tests (short-circuit before the graph runs)
# ---------------------------------------------------------------------------

def test_confirm_rejects_blank_text(isolated_test_environment):
    """Blank original_text on confirm must not register a grievance."""
    s_resp = client.post("/api/v1/intake/sessions", headers=citizen_h)
    assert s_resp.status_code == 201
    session_id = s_resp.json()["data"]["session_id"]

    resp = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers=citizen_h,
        json={"idempotency_key": "idem-blank-001", "original_text": "   "},
    )
    assert resp.status_code == 400
    assert resp.json()["success"] is False


def test_direct_create_rejects_blank_text(isolated_test_environment):
    """Direct grievance creation with blank text must be rejected."""
    resp = _create_grievance(
        {
            "idempotency_key": "idem-blank-direct-001",
            "original_text": "   ",
            "category_id": "C004",
        }
    )
    assert resp.status_code == 400
    assert resp.json()["success"] is False


def test_direct_create_rejects_unknown_category(isolated_test_environment):
    """An unknown category id must not be silently accepted."""
    resp = _create_grievance(
        {
            "idempotency_key": "idem-badcat-001",
            "original_text": "A genuine complaint about something",
            "category_id": "C999",
        }
    )
    assert resp.status_code == 400
    assert resp.json()["success"] is False


# ---------------------------------------------------------------------------
# Service-level positive tests (no graph, avoids flaky langgraph import)
# ---------------------------------------------------------------------------

async def _seed_citizen(session):
    now = datetime.now(UTC)
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")
    await session.execute(
        text(
            "INSERT INTO auth.users (id, email) "
            "VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": citizen_id, "email": "citizen@demo.in"},
    )
    session.add(
        Profile(
            id=citizen_id,
            email="citizen@demo.in",
            role="citizen",
            email_verified_at=now,
        )
    )
    session.add(
        CitizenProfile(
            id=citizen_id,
            profile_id=citizen_id,
            phone_e164="+919999999999",
            phone_verified_at=now,
            preferred_language="en",
        )
    )
    await session.flush()
    return citizen_id


def test_valid_service_create_succeeds(isolated_test_environment):
    """A valid submission is registered with a tracking number (no graph)."""

    async def _run():
        async with isolated_test_environment() as session:
            citizen_id = await _seed_citizen(session)
            payload = GrievanceCreate(
                idempotency_key="idem-svc-valid-001",
                original_text="Garbage not collected for 2 days on Station Road",
                category_id="C004",
                taluka="Nanded",
                locality="Station Road",
            )
            g = await submit_grievance(
                session, citizen_id=citizen_id, payload=payload, run_graph=False
            )
            return g

    g = asyncio.run(_run())
    assert g.tracking_no.startswith("HF-")
    assert g.category_id == "C004"
    # Category Master ground truth: C004 Garbage is not sensitive.
    assert g.sensitive is False


def test_sensitive_flag_persists_on_service_submit(isolated_test_environment):
    """A sensitive category persists sensitive=True at registration (no graph)."""

    async def _run():
        async with isolated_test_environment() as session:
            citizen_id = await _seed_citizen(session)
            payload = GrievanceCreate(
                idempotency_key="idem-svc-sens-001",
                original_text="Public health hazard complaint",
                category_id="C006",
            )
            g = await submit_grievance(
                session, citizen_id=citizen_id, payload=payload, run_graph=False
            )
            return g

    g = asyncio.run(_run())
    # C006 Public Health Hazard is sensitive in the Category Master.
    assert g.sensitive is True


def test_sensitive_grievance_cannot_be_closed(isolated_test_environment):
    """PS critical rule: a sensitive grievance must never be closed."""
    factory = isolated_test_environment

    async def _seed_and_attempt_close():
        from app.models.grievance import Grievance

        async with factory() as session:
            result = await session.execute(
                select(Department).where(Department.code == "D061")
            )
            dept = result.scalar_one()
            citizen_id = await _seed_citizen(session)
            now = datetime.now(UTC)
            officer_id = uuid4()
            await session.execute(
                text(
                    "INSERT INTO auth.users (id, email) "
                    "VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"
                ),
                {"id": officer_id, "email": "sens-close@demo.in"},
            )
            session.add(
                Profile(
                    id=officer_id,
                    email="sens-close@demo.in",
                    role="officer",
                    email_verified_at=now,
                )
            )
            session.add(
                OfficerProfile(
                    id=officer_id,
                    profile_id=officer_id,
                    department_id=dept.id,
                    can_review_sensitive=False,
                    officer_level="duty",
                )
            )
            g = Grievance(
                tracking_no="HF-SENS-CLOSE",
                citizen_id=citizen_id,
                category_id="C006",
                original_text="sensitive case",
                status="RESOLVED",
                workflow_state="RESOLVED",
                sensitive=True,
                current_department_id=dept.id,
            )
            session.add(g)
            await session.commit()
            await session.refresh(g)
            grievance_id = str(g.id)

        # Service layer: an authorised officer may not close a sensitive grievance.
        async with factory() as session:
            with pytest.raises(ValueError, match="sensitive_cannot_be_closed"):
                await update_status(
                    session,
                    UUID(grievance_id),
                    payload=StatusUpdateRequest(status="CLOSED", note="close"),
                    actor_type="USER",
                    actor_id=officer_id,
            )

            # The sensitive flag is intact and the grievance is not closed
            # (same shared store, verified after the blocked update).
            from app.repositories.grievance import get_grievance_by_id

            g = await get_grievance_by_id(session, UUID(grievance_id))
            assert g is not None
            assert g.status != "CLOSED"
            assert g.sensitive is True

        return grievance_id

    asyncio.run(_seed_and_attempt_close())
