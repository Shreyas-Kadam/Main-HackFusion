"""Phase 2 tests: sensitive grievance workflow and intake safety."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.agents.rule_based.policy import effective_policy
from app.api.deps import get_db
from app.graph.runner import run_grievance_workflow, run_intake_turn
from app.main import create_app
from app.models.grievance import Grievance
from app.models.review import HumanReview
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_phase2_app_db(isolated_test_environment):
    """Route this module's FastAPI app to the isolated test DB session."""
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_phase2_profiles(factory) -> tuple[UUID, UUID]:
    """Seed citizen, other citizen, duty officer, senior officer, admin (Postgres-safe)."""

    async def _run():
        now = datetime.now(UTC)
        async with factory() as session:
            depts = (await session.execute(select(Department))).scalars().all()
            dept_a = depts[0]
            dept_b = depts[1]

            citizen_id = UUID("00000000-0000-0000-0000-000000000001")
            duty_id = UUID("00000000-0000-0000-0000-000000000002")
            senior_id = UUID("00000000-0000-0000-0000-000000000003")
            admin_id = UUID("00000000-0000-0000-0000-000000000004")
            other_citizen_id = uuid4()

            for uid, email in (
                (citizen_id, "citizen@demo.in"),
                (duty_id, "officer@demo.in"),
                (senior_id, "senior@demo.in"),
                (admin_id, "admin@demo.in"),
                (other_citizen_id, "other2@demo.in"),
            ):
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) "
                        "VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": uid, "email": email},
                )

            session.add_all([
                Profile(id=citizen_id, email="citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919999999999",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
                Profile(id=other_citizen_id, email="other2@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=other_citizen_id,
                    profile_id=other_citizen_id,
                    phone_e164="+919999999988",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
                Profile(id=duty_id, email="officer@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=duty_id,
                    profile_id=duty_id,
                    department_id=dept_a.id,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
                Profile(id=senior_id, email="senior@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=senior_id,
                    profile_id=senior_id,
                    department_id=dept_a.id,
                    can_review_sensitive=True,
                    is_department_head=True,
                    officer_level="senior",
                ),
                Profile(id=admin_id, email="admin@demo.in", role="admin", email_verified_at=now),
            ])
            await session.commit()
            return dept_a.id, dept_b.id

    return asyncio.run(_run())


@pytest.mark.asyncio
async def test_prescreen_blocks_llm_call_on_sensitive_intake_turn(monkeypatch):
    """Sensitive complaint text must never be forwarded to the external LLM."""
    called = {"llm": 0}

    async def _fail_if_called(**_kwargs):
        called["llm"] += 1
        raise AssertionError("intake_extraction must not be called for sensitive text")

    import app.agents.llm_based.intake as intake_mod

    monkeypatch.setattr(intake_mod, "intake_extraction", _fail_if_called)

    output = await run_intake_turn(
        {"text": "Reporting domestic violence and assault at home", "language": "en"}
    )
    assert called["llm"] == 0
    assert output["sensitive"] is True
    assert output["keyword_sensitive"] is True
    assert output["manual_form_required"] is True
    assert output["llm_skipped"] is True


@pytest.mark.asyncio
async def test_graph_skips_llm_and_embeddings_for_sensitive_case(monkeypatch):
    """Workflow graph skips intake LLM and retrieval embeddings when sensitive."""
    calls = {"llm": 0, "retrieval": 0}

    async def _fake_intake(**_kwargs):
        calls["llm"] += 1
        return {"category_id": "C001", "normalized_text_en": "x", "sensitivity_signal": False}

    async def _fake_retrieval(**_kwargs):
        calls["retrieval"] += 1
        return {"retrieved_cases": [], "warnings": []}

    import app.graph.nodes as nodes_mod

    monkeypatch.setattr(nodes_mod, "intake_extraction", _fake_intake)
    monkeypatch.setattr(nodes_mod, "retrieve_historical_cases", _fake_retrieval)

    output = await run_grievance_workflow({
        "grievance_id": str(uuid4()),
        "citizen_id": str(uuid4()),
        "original_text": "Reporting domestic violence complaint urgently",
        "original_language": "en",
        "normalized_text_en": "",
        "category_id": "C001",
        "location": {},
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
    })

    assert calls["llm"] == 0
    assert calls["retrieval"] == 0
    assert output["sensitive"] is True
    assert output["policy_route"] == "SENSITIVE_REVIEW"
    assert output["human_review_required"] is True


@pytest.mark.asyncio
async def test_graph_propagates_model_sensitive_signal(monkeypatch):
    """Model sensitivity_signal must feed policy check and route to SENSITIVE_REVIEW."""

    async def _fake_intake(**_kwargs):
        return {
            "category_id": "C001",
            "normalized_text_en": "subtle sensitive case",
            "sensitivity_signal": True,
            "location": {},
            "missing_fields": [],
        }

    import app.graph.nodes as nodes_mod

    monkeypatch.setattr(nodes_mod, "intake_extraction", _fake_intake)

    output = await run_grievance_workflow({
        "grievance_id": str(uuid4()),
        "citizen_id": str(uuid4()),
        "original_text": "I need private help with a serious family matter",
        "original_language": "en",
        "normalized_text_en": "",
        "category_id": "C001",
        "location": {},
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
    })

    assert output["sensitive"] is True
    assert output["policy_route"] == "SENSITIVE_REVIEW"
    assert output["human_review_required"] is True


@pytest.mark.asyncio
async def test_effective_policy_one_way_ratchet_never_downgrades():
    """Sensitive flag must never downgrade even if category is missing or unknown."""
    res_none = await effective_policy(
        category_id=None,
        previously_sensitive=True,
    )
    assert res_none["sensitive"] is True
    assert res_none["route"] == "SENSITIVE_REVIEW"

    res_unknown = await effective_policy(
        category_id="DOES_NOT_EXIST",
        keyword_sensitive=True,
    )
    assert res_unknown["sensitive"] is True
    assert res_unknown["route"] == "SENSITIVE_REVIEW"


def test_sensitive_submission_persists_flag_and_creates_review(isolated_test_environment):
    """Submitting a sensitive grievance persists sensitive=True and creates HumanReview."""
    _seed_phase2_profiles(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}

    resp = client.post(
        "/api/v1/grievances",
        headers=citizen_h,
        json={
            "idempotency_key": "phase2-sens-submit-001",
            "original_text": "Domestic violence and harassment complaint",
            "original_language": "en",
            "category_id": "C001",
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["sensitive"] is True
    assert data["status"] == "IN_REVIEW"
    assert data["workflow_state"] == "HUMAN_REVIEW_PENDING"

    grievance_id = UUID(data["id"])

    async def _check_db():
        async with isolated_test_environment() as session:
            rev = (
                await session.execute(
                    select(HumanReview).where(HumanReview.grievance_id == grievance_id)
                )
            ).scalars().all()
            assert len(rev) == 1
            assert rev[0].review_type == "SENSITIVE_REVIEW"
            assert rev[0].status == "PENDING"

    asyncio.run(_check_db())


def test_evidence_endpoints_protect_sensitive_grievances(isolated_test_environment):
    """Evidence submit/verdict enforce auth, role, department, and sensitivity rules."""
    dept_a_id, _ = _seed_phase2_profiles(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    senior_h = {"Authorization": "Bearer mock-senior-token"}

    # Create a sensitive grievance in dept_a
    create_resp = client.post(
        "/api/v1/grievances",
        headers=citizen_h,
        json={
            "idempotency_key": "phase2-ev-001",
            "original_text": "Domestic violence evidence protection test",
            "original_language": "en",
            "category_id": "C001",
        },
    )
    assert create_resp.status_code == 201
    grievance_id = create_resp.json()["data"]["id"]

    async def _set_dept():
        async with isolated_test_environment() as session:
            g = (
                await session.execute(
                    select(Grievance).where(Grievance.id == UUID(grievance_id))
                )
            ).scalar_one()
            g.current_department_id = dept_a_id
            g.sensitive = True
            await session.commit()

    asyncio.run(_set_dept())

    # Unauthenticated -> 401
    assert client.get(f"/api/v1/evidence/{grievance_id}/verdict").status_code == 401
    assert client.post(f"/api/v1/evidence/{grievance_id}/submit", json={}).status_code == 401

    # Owner citizen can read verdict, cannot submit repair evidence
    assert client.get(f"/api/v1/evidence/{grievance_id}/verdict", headers=citizen_h).status_code == 200
    assert client.post(
        f"/api/v1/evidence/{grievance_id}/submit",
        headers=citizen_h,
        json={"photo_before_url": "before", "photo_after_url": "after"},
    ).status_code == 403

    # Duty officer without can_review_sensitive -> 403 on both
    assert client.get(f"/api/v1/evidence/{grievance_id}/verdict", headers=duty_h).status_code == 403
    assert client.post(
        f"/api/v1/evidence/{grievance_id}/submit",
        headers=duty_h,
        json={"photo_before_url": "before", "photo_after_url": "after"},
    ).status_code == 403

    # Senior officer with can_review_sensitive -> 200 on both
    sub = client.post(
        f"/api/v1/evidence/{grievance_id}/submit",
        headers=senior_h,
        json={},
    )
    assert sub.status_code == 200
    ver = client.get(f"/api/v1/evidence/{grievance_id}/verdict", headers=senior_h)
    assert ver.status_code == 200


def test_e2e_sensitive_intake_ratchet_persists_across_edit_and_retry(isolated_test_environment, monkeypatch):
    """End-to-end Phase 2 flow: sensitive intake -> edit text -> confirm -> retry -> review -> room."""
    from app.realtime.rooms import is_room_authorized

    dept_a_id, _ = _seed_phase2_profiles(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    senior_h = {"Authorization": "Bearer mock-senior-token"}

    llm_calls = {"count": 0}

    async def _fail_llm(**_kwargs):
        llm_calls["count"] += 1
        raise AssertionError("LLM must not be called for sensitive intake")

    import app.agents.llm_based.intake as intake_mod

    monkeypatch.setattr(intake_mod, "intake_extraction", _fail_llm)

    # 1. Start intake session and submit sensitive message
    s_resp = client.post("/api/v1/intake/sessions", headers=citizen_h)
    assert s_resp.status_code == 201
    session_id = s_resp.json()["data"]["session_id"]

    m_resp = client.post(
        f"/api/v1/intake/sessions/{session_id}/messages",
        headers=citizen_h,
        json={"text": "Domestic violence threat at home", "language": "en"},
    )
    assert m_resp.status_code == 200
    assert m_resp.json()["data"]["sensitive"] is True
    assert m_resp.json()["data"]["llm_skipped"] is True
    assert llm_calls["count"] == 0

    # 2. Citizen confirms with EDITED benign text — sensitivity must NOT downgrade
    c1 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers=citizen_h,
        json={
            "idempotency_key": "phase2-e2e-ratchet-001",
            "category_id": "C001",
            "original_text": "Edited general complaint text",
        },
    )
    assert c1.status_code == 200
    grievance_id = c1.json()["data"]["id"]
    tracking_no = c1.json()["data"]["tracking_no"]

    # 3. Retry confirmation returns same grievance without duplicating HumanReview
    c2 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers=citizen_h,
        json={"idempotency_key": "phase2-e2e-ratchet-001"},
    )
    assert c2.status_code == 200
    assert c2.json()["data"]["tracking_no"] == tracking_no

    async def _set_dept_and_check_review():
        async with isolated_test_environment() as session:
            g = (
                await session.execute(select(Grievance).where(Grievance.id == UUID(grievance_id)))
            ).scalar_one()
            assert g.sensitive is True
            assert g.status == "IN_REVIEW"
            g.current_department_id = dept_a_id
            await session.commit()

            reviews = (
                await session.execute(
                    select(HumanReview).where(HumanReview.grievance_id == UUID(grievance_id))
                )
            ).scalars().all()
            assert len(reviews) == 1
            assert reviews[0].review_type == "SENSITIVE_REVIEW"
            return str(reviews[0].id)

    review_id = asyncio.run(_set_dept_and_check_review())

    # 4. Duty officer blocked across queue, detail, timeline, reviews, evidence, and Socket.IO room
    duty_ids = {i["id"] for i in client.get("/api/v1/grievances", headers=duty_h).json()["data"]["items"]}
    assert grievance_id not in duty_ids
    assert client.get(f"/api/v1/grievances/{grievance_id}", headers=duty_h).status_code == 403
    assert client.get(f"/api/v1/grievances/{grievance_id}/timeline", headers=duty_h).status_code == 403
    assert client.get(f"/api/v1/evidence/{grievance_id}/verdict", headers=duty_h).status_code == 403
    assert client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=duty_h,
        json={"decision": "APPROVED"},
    ).status_code == 403

    # 5. Senior officer can view, decide review, and join Socket.IO room
    assert client.get(f"/api/v1/grievances/{grievance_id}", headers=senior_h).status_code == 200
    assert client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=senior_h,
        json={"decision": "APPROVED", "notes": "Verified confidentially"},
    ).status_code == 200

    async def _check_rooms():
        duty = {"profile_id": "00000000-0000-0000-0000-000000000002", "role": "officer"}
        senior = {"profile_id": "00000000-0000-0000-0000-000000000003", "role": "officer"}
        assert await is_room_authorized(f"grievance:{grievance_id}", duty) is False
        assert await is_room_authorized(f"grievance:{grievance_id}", senior) is True

    asyncio.run(_check_rooms())
    assert llm_calls["count"] == 0
