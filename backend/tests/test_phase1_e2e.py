"""End-to-end backend tests covering Phase 0 & Phase 1 workflows.

Verifies the complete citizen -> officer -> review -> admin -> citizen lifecycle
for both normal and sensitive grievances, including Socket.IO room enforcement
and negative authorization assertions, using the isolated test database.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import main as app_main
from app.api.deps import get_db
from app.main import create_app
from app.models.grievance import Grievance
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.realtime.rooms import is_room_authorized

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_e2e_app_db(isolated_test_environment):
    """Route this test module's FastAPI app to the isolated test DB session."""
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_profiles_in_dept(factory) -> tuple[UUID, UUID]:
    """Seed citizen, duty officer, senior officer (dept_a) and return (dept_a_id, dept_b_id)."""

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

            session.add_all([
                Profile(id=citizen_id, email="citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919999999999",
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


def _assign_grievance_department(factory, grievance_id: str, department_id: UUID, *, sensitive: bool = False) -> None:
    async def _run():
        async with factory() as session:
            result = await session.execute(
                select(Grievance).where(Grievance.id == UUID(grievance_id))
            )
            g = result.scalar_one()
            g.current_department_id = department_id
            if sensitive:
                g.sensitive = True
                g.identity_hiding = True
            await session.commit()

    asyncio.run(_run())


def test_e2e_citizen_officer_admin_normal_lifecycle(isolated_test_environment, monkeypatch):
    """Full normal workflow: auth -> intake -> confirm -> officer action -> review -> tracking -> admin."""
    dept_a_id, dept_b_id = _seed_profiles_in_dept(isolated_test_environment)

    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    admin_h = {"Authorization": "Bearer mock-admin-token"}

    # 1. Citizen checks profile
    me = client.get("/api/v1/me", headers=citizen_h)
    assert me.status_code == 200
    assert me.json()["data"]["profile"]["role"] == "citizen"

    # 2. Citizen starts intake session, sends message, confirms idempotently
    s_resp = client.post("/api/v1/intake/sessions", headers=citizen_h)
    assert s_resp.status_code == 201
    session_id = s_resp.json()["data"]["session_id"]

    m_resp = client.post(
        f"/api/v1/intake/sessions/{session_id}/messages",
        headers=citizen_h,
        json={"text": "Large pothole near MG Road bus stand causing traffic", "language": "en"},
    )
    assert m_resp.status_code == 200

    c1 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers=citizen_h,
        json={"idempotency_key": "e2e-normal-001", "category_id": "C001"},
    )
    assert c1.status_code == 200
    tracking_no = c1.json()["data"]["tracking_no"]
    assert tracking_no.startswith("HF-")

    # Repeat confirm returns same tracking number
    c2 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers=citizen_h,
        json={"idempotency_key": "e2e-normal-001", "category_id": "C001"},
    )
    assert c2.status_code == 200
    assert c2.json()["data"]["tracking_no"] == tracking_no

    # 3. Resolve created grievance and ensure assigned to dept_a for officer queue check
    c_list = client.get("/api/v1/grievances", headers=citizen_h)
    assert c_list.status_code == 200
    grievance_id = str(c_list.json()["data"]["items"][0]["id"])
    _assign_grievance_department(isolated_test_environment, grievance_id, dept_a_id)

    # 4. Citizen cannot mutate status, assign, review, or activate policy
    assert client.patch(
        f"/api/v1/grievances/{grievance_id}/status",
        headers=citizen_h,
        json={"status": "CLOSED"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/grievances/{grievance_id}/assign",
        headers=citizen_h,
        json={"department_id": str(dept_a_id)},
    ).status_code == 403
    assert client.get("/api/v1/reviews", headers=citizen_h).status_code == 403
    assert client.post("/api/v1/policy/activate", headers=citizen_h, json={"files": {}}).status_code == 403

    # 5. Duty officer sees case in queue, updates status, creates & decides non-sensitive review
    o_list = client.get("/api/v1/grievances", headers=duty_h)
    assert o_list.status_code == 200
    assert grievance_id in {i["id"] for i in o_list.json()["data"]["items"]}

    upd = client.patch(
        f"/api/v1/grievances/{grievance_id}/status",
        headers=duty_h,
        json={"status": "IN_PROGRESS", "note": "Field team dispatched"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["status"] == "IN_PROGRESS"

    # Cross-department reassign denied for duty officer, allowed for admin
    assert client.post(
        f"/api/v1/grievances/{grievance_id}/assign",
        headers=duty_h,
        json={"department_id": str(dept_b_id)},
    ).status_code == 403

    rev_create = client.post(
        "/api/v1/reviews",
        headers=duty_h,
        json={"grievance_id": grievance_id, "review_type": "LOW_CONFIDENCE", "reason": "Verify site"},
    )
    assert rev_create.status_code == 200
    review_id = rev_create.json()["data"]["review_id"]

    rev_decide = client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=duty_h,
        json={"decision": "APPROVED", "notes": "Confirmed"},
    )
    assert rev_decide.status_code == 200
    assert rev_decide.json()["data"]["decision"] == "APPROVED"

    # 6. Citizen tracks updated status & timeline
    detail = client.get(f"/api/v1/grievances/{grievance_id}", headers=citizen_h)
    assert detail.status_code == 200
    assert detail.json()["data"]["status"] == "IN_PROGRESS"

    timeline = client.get(f"/api/v1/grievances/{grievance_id}/timeline", headers=citizen_h)
    assert timeline.status_code == 200
    statuses = [t["to_status"] for t in timeline.json()["data"]["timeline"]]
    assert "IN_PROGRESS" in statuses

    # 7. Socket.IO room authorization works end-to-end
    async def _check_rooms():
        entered: list[tuple[str, str]] = []

        async def _fake_get_session(_sid):
            return {"profile_id": "00000000-0000-0000-0000-000000000001", "role": "citizen"}

        async def _fake_enter_room(sid, room):
            entered.append((sid, room))

        monkeypatch.setattr(app_main.sio, "get_session", _fake_get_session)
        monkeypatch.setattr(app_main.sio, "enter_room", _fake_enter_room)

        ok = await app_main.join_room("e2e-sid", {"room": f"grievance:{grievance_id}"})
        assert ok["ok"] is True
        assert entered == [("e2e-sid", f"grievance:{grievance_id}")]

        denied = await app_main.join_room("e2e-sid", {"room": "staff:00000000-0000-0000-0000-000000000002"})
        assert denied["ok"] is False
        assert len(entered) == 1

    asyncio.run(_check_rooms())

    # 8. Admin can access dashboard & policy activate
    assert client.get("/api/v1/admin/dashboard", headers=admin_h).status_code == 200
    assert client.post(
        "/api/v1/policy/activate",
        headers=admin_h,
        json={"files": {}, "content_hash": "e2e-policy-1"},
    ).status_code == 200


def test_e2e_sensitive_grievance_protection_lifecycle(isolated_test_environment):
    """Sensitive grievance stays hidden from duty officer across REST, reviews, and rooms."""
    dept_a_id, _ = _seed_profiles_in_dept(isolated_test_environment)

    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    senior_h = {"Authorization": "Bearer mock-senior-token"}

    create_resp = client.post(
        "/api/v1/grievances",
        headers=citizen_h,
        json={
            "idempotency_key": "e2e-sens-001",
            "original_text": "Confidential harassment report requiring protection",
            "original_language": "en",
            "category_id": "C001",
        },
    )
    assert create_resp.status_code == 201
    grievance_id = str(create_resp.json()["data"]["id"])
    _assign_grievance_department(isolated_test_environment, grievance_id, dept_a_id, sensitive=True)

    # Duty officer cannot see, inspect timeline, update, or join Socket.IO room
    duty_ids = {i["id"] for i in client.get("/api/v1/grievances", headers=duty_h).json()["data"]["items"]}
    assert grievance_id not in duty_ids
    assert client.get(f"/api/v1/grievances/{grievance_id}", headers=duty_h).status_code == 403
    assert client.get(f"/api/v1/grievances/{grievance_id}/timeline", headers=duty_h).status_code == 403
    assert client.patch(
        f"/api/v1/grievances/{grievance_id}/status",
        headers=duty_h,
        json={"status": "IN_PROGRESS"},
    ).status_code == 403

    # Senior officer creates & decides sensitive review, updates status
    rev = client.post(
        "/api/v1/reviews",
        headers=senior_h,
        json={"grievance_id": grievance_id, "review_type": "SENSITIVE_REVIEW", "reason": "Protected case"},
    )
    assert rev.status_code == 200
    review_id = rev.json()["data"]["review_id"]

    # Duty officer blocked from viewing or deciding sensitive review
    duty_rev_ids = {i["review_id"] for i in client.get("/api/v1/reviews", headers=duty_h).json()["data"]["items"]}
    assert review_id not in duty_rev_ids
    assert client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=duty_h,
        json={"decision": "APPROVED"},
    ).status_code == 403

    # Senior officer can decide sensitive review
    assert client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=senior_h,
        json={"decision": "APPROVED", "notes": "Protected handling confirmed"},
    ).status_code == 200

    # Socket.IO room reflects sensitivity rule
    async def _check_rooms():
        duty = {"profile_id": "00000000-0000-0000-0000-000000000002", "role": "officer"}
        senior = {"profile_id": "00000000-0000-0000-0000-000000000003", "role": "officer"}
        assert await is_room_authorized(f"grievance:{grievance_id}", duty) is False
        assert await is_room_authorized(f"grievance:{grievance_id}", senior) is True

    asyncio.run(_check_rooms())
