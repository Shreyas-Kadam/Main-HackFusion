"""Phase 1 security and access-control tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.main import create_app

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_security_app_db(isolated_test_environment):
    """Ensure tests use the isolated per-test DB session."""
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Unit 1: Policy activation/validation & Admin dashboard authorization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,path,payload",
    [
        ("POST", "/api/v1/policy/validate", {"files": {}}),
        ("POST", "/api/v1/policy/activate", {"files": {}, "content_hash": "hash-1"}),
        ("GET", "/api/v1/admin/dashboard", None),
    ],
)
def test_admin_and_policy_routes_require_authentication(method, path, payload):
    """Unauthenticated callers must receive 401."""
    if method == "POST":
        resp = client.post(path, json=payload)
    else:
        resp = client.get(path)
    assert resp.status_code == 401


@pytest.mark.parametrize(
    "token",
    ["mock-dev-token", "mock-officer-token", "mock-senior-token"],
)
@pytest.mark.parametrize(
    "method,path,payload",
    [
        ("POST", "/api/v1/policy/validate", {"files": {}}),
        ("POST", "/api/v1/policy/activate", {"files": {}, "content_hash": "hash-2"}),
        ("GET", "/api/v1/admin/dashboard", None),
    ],
)
def test_admin_and_policy_routes_deny_non_admins(token, method, path, payload):
    """Citizens, duty officers, and senior officers must receive 403."""
    headers = {"Authorization": f"Bearer {token}"}
    if method == "POST":
        resp = client.post(path, headers=headers, json=payload)
    else:
        resp = client.get(path, headers=headers)
    assert resp.status_code == 403


def test_admin_can_access_dashboard_and_policy_routes():
    """Admin role must be allowed on dashboard, validate, and activate."""
    headers = {"Authorization": "Bearer mock-admin-token"}

    dash = client.get("/api/v1/admin/dashboard", headers=headers)
    assert dash.status_code == 200

    validate = client.post(
        "/api/v1/policy/validate",
        headers=headers,
        json={"files": {}},
    )
    assert validate.status_code == 200
    assert validate.json()["success"] is True

    activate = client.post(
        "/api/v1/policy/activate",
        headers=headers,
        json={"files": {}, "content_hash": "admin-hash-1"},
    )
    assert activate.status_code == 200
    assert activate.json()["success"] is True


# ---------------------------------------------------------------------------
# Helpers for Units 2 & 3: Grievance read, timeline, sensitivity, status, assign
# ---------------------------------------------------------------------------


def _seed_grievance_fixtures(factory):
    """Seed two departments, citizens, officers, and normal/sensitive grievances."""
    import asyncio
    from datetime import UTC, datetime
    from uuid import uuid4

    from sqlalchemy import select, text

    from app.models.grievance import Grievance
    from app.models.user import CitizenProfile, Department, OfficerProfile, Profile

    async def _run():
        now = datetime.now(UTC)
        async with factory() as session:
            depts = (await session.execute(select(Department))).scalars().all()
            dept_a = depts[0]
            dept_b = depts[1]

            # Owner citizen (matches mock-dev-token)
            owner_id = __import__("uuid").UUID("00000000-0000-0000-0000-000000000001")
            other_citizen_id = uuid4()
            no_dept_officer_id = uuid4()
            other_dept_officer_id = uuid4()
            duty_officer_id = __import__("uuid").UUID("00000000-0000-0000-0000-000000000002")
            senior_officer_id = __import__("uuid").UUID("00000000-0000-0000-0000-000000000003")

            # Ensure parent auth.users rows exist before inserting profiles
            # (required by fk_profiles_id_users on PostgreSQL; no-op on in-memory DB).
            for auth_id, auth_email in (
                (owner_id, "citizen@demo.in"),
                (other_citizen_id, "other@demo.in"),
                (duty_officer_id, "officer@demo.in"),
                (senior_officer_id, "senior@demo.in"),
                (other_dept_officer_id, "otherdept@demo.in"),
                (no_dept_officer_id, "nodept@demo.in"),
            ):
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) "
                        "VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": auth_id, "email": auth_email},
                )

            session.add_all([
                Profile(id=owner_id, email="citizen@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(id=owner_id, profile_id=owner_id, phone_e164="+919999999991", phone_verified_at=now),
                Profile(id=other_citizen_id, email="other@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(id=other_citizen_id, profile_id=other_citizen_id, phone_e164="+919999999992", phone_verified_at=now),
                Profile(id=duty_officer_id, email="officer@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=duty_officer_id,
                    profile_id=duty_officer_id,
                    department_id=dept_a.id,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
                Profile(id=senior_officer_id, email="senior@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=senior_officer_id,
                    profile_id=senior_officer_id,
                    department_id=dept_a.id,
                    can_review_sensitive=True,
                    is_department_head=True,
                    officer_level="senior",
                ),
                Profile(id=other_dept_officer_id, email="otherdept@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=other_dept_officer_id,
                    profile_id=other_dept_officer_id,
                    department_id=dept_b.id,
                    can_review_sensitive=True,
                    officer_level="senior",
                ),
                Profile(id=no_dept_officer_id, email="nodept@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=no_dept_officer_id,
                    profile_id=no_dept_officer_id,
                    department_id=None,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
            ])
            await session.flush()

            g_normal = Grievance(
                tracking_no=f"HF-TEST-{uuid4().hex[:6].upper()}",
                citizen_id=owner_id,
                original_text="Normal road pothole",
                status="ASSIGNED",
                workflow_state="AUTO_ASSIGNED",
                current_department_id=dept_a.id,
                sensitive=False,
            )
            g_sensitive = Grievance(
                tracking_no=f"HF-SENS-{uuid4().hex[:6].upper()}",
                citizen_id=owner_id,
                original_text="Sensitive harassment complaint",
                status="IN_REVIEW",
                workflow_state="HUMAN_REVIEW_PENDING",
                current_department_id=dept_a.id,
                sensitive=True,
                identity_hiding=True,
            )
            g_other_owner = Grievance(
                tracking_no=f"HF-OTHR-{uuid4().hex[:6].upper()}",
                citizen_id=other_citizen_id,
                original_text="Another citizen grievance",
                status="ASSIGNED",
                workflow_state="AUTO_ASSIGNED",
                current_department_id=dept_b.id,
                sensitive=False,
            )
            session.add_all([g_normal, g_sensitive, g_other_owner])
            await session.commit()

            return {
                "dept_a_id": str(dept_a.id),
                "dept_b_id": str(dept_b.id),
                "normal_id": str(g_normal.id),
                "sensitive_id": str(g_sensitive.id),
                "other_owner_id": str(g_other_owner.id),
                "other_citizen_id": other_citizen_id,
                "other_dept_officer_id": other_dept_officer_id,
                "no_dept_officer_id": no_dept_officer_id,
            }

    return asyncio.run(_run())


def _as_profile(profile_id, role: str):
    """Temporarily override get_current_profile for a specific profile in tests."""
    from app.api.deps import get_current_profile
    from app.models.user import Profile

    async def _override():
        return Profile(id=profile_id, email=f"{role}@test.local", role=role)

    app.dependency_overrides[get_current_profile] = _override


def _clear_profile_override():
    from app.api.deps import get_current_profile

    app.dependency_overrides.pop(get_current_profile, None)


def test_grievance_read_and_timeline_ownership_and_missing_profile(isolated_test_environment):
    """Citizens can only read their own grievance/timeline; missing profile fails closed."""
    from uuid import uuid4

    fx = _seed_grievance_fixtures(isolated_test_environment)
    headers = {"Authorization": "Bearer mock-dev-token"}

    # Owner citizen can read own normal and sensitive grievances and timelines
    assert client.get(f"/api/v1/grievances/{fx['normal_id']}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/grievances/{fx['normal_id']}/timeline", headers=headers).status_code == 200
    assert client.get(f"/api/v1/grievances/{fx['sensitive_id']}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/grievances/{fx['sensitive_id']}/timeline", headers=headers).status_code == 200

    # Owner citizen cannot read another citizen's grievance or timeline
    assert client.get(f"/api/v1/grievances/{fx['other_owner_id']}", headers=headers).status_code == 403
    assert client.get(f"/api/v1/grievances/{fx['other_owner_id']}/timeline", headers=headers).status_code == 403

    # Citizen with missing CitizenProfile must be denied (fail closed)
    _as_profile(uuid4(), "citizen")
    try:
        assert client.get(f"/api/v1/grievances/{fx['normal_id']}").status_code == 403
        assert client.get(f"/api/v1/grievances/{fx['normal_id']}/timeline").status_code == 403
    finally:
        _clear_profile_override()


def test_grievance_officer_department_and_sensitivity_scoping(isolated_test_environment):
    """Officers are strictly scoped to department and sensitivity permission."""
    fx = _seed_grievance_fixtures(isolated_test_environment)
    duty_headers = {"Authorization": "Bearer mock-officer-token"}
    senior_headers = {"Authorization": "Bearer mock-senior-token"}
    admin_headers = {"Authorization": "Bearer mock-admin-token"}

    # Duty officer in dept_a: sees normal only, denied on sensitive & dept_b
    duty_list = client.get("/api/v1/grievances", headers=duty_headers)
    assert duty_list.status_code == 200
    duty_ids = {item["id"] for item in duty_list.json()["data"]["items"]}
    assert fx["normal_id"] in duty_ids
    assert fx["sensitive_id"] not in duty_ids
    assert fx["other_owner_id"] not in duty_ids

    assert client.get(f"/api/v1/grievances/{fx['normal_id']}", headers=duty_headers).status_code == 200
    assert client.get(f"/api/v1/grievances/{fx['sensitive_id']}", headers=duty_headers).status_code == 403
    assert client.get(f"/api/v1/grievances/{fx['sensitive_id']}/timeline", headers=duty_headers).status_code == 403
    assert client.get(f"/api/v1/grievances/{fx['other_owner_id']}", headers=duty_headers).status_code == 403
    assert client.get(f"/api/v1/grievances/{fx['other_owner_id']}/timeline", headers=duty_headers).status_code == 403

    # Senior officer in dept_a with can_review_sensitive: sees normal + sensitive, not dept_b
    senior_list = client.get("/api/v1/grievances", headers=senior_headers)
    assert senior_list.status_code == 200
    senior_ids = {item["id"] for item in senior_list.json()["data"]["items"]}
    assert fx["normal_id"] in senior_ids
    assert fx["sensitive_id"] in senior_ids
    assert fx["other_owner_id"] not in senior_ids

    assert client.get(f"/api/v1/grievances/{fx['sensitive_id']}", headers=senior_headers).status_code == 200
    assert client.get(f"/api/v1/grievances/{fx['other_owner_id']}", headers=senior_headers).status_code == 403

    # Officer with no department: empty list, 403 on detail & timeline
    _as_profile(fx["no_dept_officer_id"], "officer")
    try:
        empty_list = client.get("/api/v1/grievances")
        assert empty_list.status_code == 200
        assert empty_list.json()["data"]["items"] == []
        assert client.get(f"/api/v1/grievances/{fx['normal_id']}").status_code == 403
        assert client.get(f"/api/v1/grievances/{fx['normal_id']}/timeline").status_code == 403
    finally:
        _clear_profile_override()

    # Admin sees all
    admin_list = client.get("/api/v1/grievances", headers=admin_headers)
    assert admin_list.status_code == 200
    admin_ids = {item["id"] for item in admin_list.json()["data"]["items"]}
    assert {fx["normal_id"], fx["sensitive_id"], fx["other_owner_id"]}.issubset(admin_ids)


def test_grievance_status_update_and_assign_authorization(isolated_test_environment):
    """Status update and assignment enforce role, department, and sensitivity rules."""
    fx = _seed_grievance_fixtures(isolated_test_environment)
    citizen_headers = {"Authorization": "Bearer mock-dev-token"}
    duty_headers = {"Authorization": "Bearer mock-officer-token"}
    senior_headers = {"Authorization": "Bearer mock-senior-token"}
    admin_headers = {"Authorization": "Bearer mock-admin-token"}

    # Unauthenticated -> 401
    assert client.patch(f"/api/v1/grievances/{fx['normal_id']}/status", json={"status": "IN_PROGRESS"}).status_code == 401
    assert client.post(f"/api/v1/grievances/{fx['normal_id']}/assign", json={"department_id": fx["dept_a_id"]}).status_code == 401

    # Citizen -> 403
    assert client.patch(
        f"/api/v1/grievances/{fx['normal_id']}/status",
        headers=citizen_headers,
        json={"status": "CLOSED"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/grievances/{fx['normal_id']}/assign",
        headers=citizen_headers,
        json={"department_id": fx["dept_a_id"]},
    ).status_code == 403

    # Duty officer: can update/assign normal in dept_a, denied on sensitive & cross-dept
    assert client.patch(
        f"/api/v1/grievances/{fx['normal_id']}/status",
        headers=duty_headers,
        json={"status": "IN_PROGRESS", "note": "crew dispatched"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/grievances/{fx['normal_id']}/assign",
        headers=duty_headers,
        json={"department_id": fx["dept_a_id"], "reason": "rebalance"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/grievances/{fx['normal_id']}/assign",
        headers=duty_headers,
        json={"department_id": fx["dept_b_id"], "reason": "cross-dept"},
    ).status_code == 403
    assert client.patch(
        f"/api/v1/grievances/{fx['sensitive_id']}/status",
        headers=duty_headers,
        json={"status": "IN_PROGRESS"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/grievances/{fx['sensitive_id']}/assign",
        headers=duty_headers,
        json={"department_id": fx["dept_a_id"]},
    ).status_code == 403

    # Out-of-department officer -> 403
    _as_profile(fx["other_dept_officer_id"], "officer")
    try:
        assert client.patch(
            f"/api/v1/grievances/{fx['normal_id']}/status",
            json={"status": "RESOLVED"},
        ).status_code == 403
        assert client.post(
            f"/api/v1/grievances/{fx['normal_id']}/assign",
            json={"department_id": fx["dept_b_id"]},
        ).status_code == 403
    finally:
        _clear_profile_override()

    # Senior officer with can_review_sensitive in dept_a -> 200 on sensitive
    assert client.patch(
        f"/api/v1/grievances/{fx['sensitive_id']}/status",
        headers=senior_headers,
        json={"status": "IN_PROGRESS", "note": "senior review started"},
    ).status_code == 200

    # Admin can assign cross-department
    assert client.post(
        f"/api/v1/grievances/{fx['normal_id']}/assign",
        headers=admin_headers,
        json={"department_id": fx["dept_b_id"], "reason": "admin transfer"},
    ).status_code == 200


# ---------------------------------------------------------------------------
# Unit 4: Human review queue, creation, and decision authorization
# ---------------------------------------------------------------------------


def _seed_reviews(factory, fx: dict) -> dict:
    """Seed one normal review and one sensitive review linked to fixtures."""
    import asyncio
    from uuid import UUID

    from app.models.review import HumanReview

    async def _run():
        async with factory() as session:
            r_normal = HumanReview(
                grievance_id=UUID(fx["normal_id"]),
                review_type="LOW_CONFIDENCE",
                status="PENDING",
                reason="Needs department verification",
                requested_by_type="AI_SYSTEM",
            )
            r_sensitive = HumanReview(
                grievance_id=UUID(fx["sensitive_id"]),
                review_type="SENSITIVE_REVIEW",
                status="PENDING",
                reason="Sensitive complaint requires senior officer",
                requested_by_type="AI_SYSTEM",
            )
            r_other_dept = HumanReview(
                grievance_id=UUID(fx["other_owner_id"]),
                review_type="LOW_CONFIDENCE",
                status="PENDING",
                reason="Other dept review",
                requested_by_type="AI_SYSTEM",
            )
            session.add_all([r_normal, r_sensitive, r_other_dept])
            await session.commit()
            return {
                "normal_review_id": str(r_normal.id),
                "sensitive_review_id": str(r_sensitive.id),
                "other_dept_review_id": str(r_other_dept.id),
            }

    return asyncio.run(_run())


def test_reviews_authorization(isolated_test_environment):
    """Reviews enforce officer/admin role, department scope, and sensitive permission."""
    fx = _seed_grievance_fixtures(isolated_test_environment)
    rv = _seed_reviews(isolated_test_environment, fx)

    citizen_headers = {"Authorization": "Bearer mock-dev-token"}
    duty_headers = {"Authorization": "Bearer mock-officer-token"}
    senior_headers = {"Authorization": "Bearer mock-senior-token"}
    admin_headers = {"Authorization": "Bearer mock-admin-token"}

    # Unauthenticated -> 401
    assert client.get("/api/v1/reviews").status_code == 401
    assert client.post("/api/v1/reviews", json={"grievance_id": fx["normal_id"]}).status_code == 401
    assert client.post(
        f"/api/v1/reviews/{rv['normal_review_id']}/decision",
        json={"decision": "APPROVED"},
    ).status_code == 401

    # Citizen -> 403 on list, create, decision
    assert client.get("/api/v1/reviews", headers=citizen_headers).status_code == 403
    assert client.post(
        "/api/v1/reviews",
        headers=citizen_headers,
        json={"grievance_id": fx["normal_id"]},
    ).status_code == 403
    assert client.post(
        f"/api/v1/reviews/{rv['normal_review_id']}/decision",
        headers=citizen_headers,
        json={"decision": "APPROVED"},
    ).status_code == 403

    # Duty officer in dept_a: sees only normal review, denied on sensitive & other dept
    duty_list = client.get("/api/v1/reviews", headers=duty_headers)
    assert duty_list.status_code == 200
    duty_review_ids = {item["review_id"] for item in duty_list.json()["data"]["items"]}
    assert rv["normal_review_id"] in duty_review_ids
    assert rv["sensitive_review_id"] not in duty_review_ids
    assert rv["other_dept_review_id"] not in duty_review_ids

    assert client.post(
        f"/api/v1/reviews/{rv['sensitive_review_id']}/decision",
        headers=duty_headers,
        json={"decision": "APPROVED"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/reviews/{rv['other_dept_review_id']}/decision",
        headers=duty_headers,
        json={"decision": "APPROVED"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/reviews/{rv['normal_review_id']}/decision",
        headers=duty_headers,
        json={"decision": "APPROVED", "notes": "verified"},
    ).status_code == 200

    # Duty officer cannot create review for sensitive or out-of-department grievance
    assert client.post(
        "/api/v1/reviews",
        headers=duty_headers,
        json={"grievance_id": fx["sensitive_id"], "review_type": "SENSITIVE_REVIEW"},
    ).status_code == 403
    assert client.post(
        "/api/v1/reviews",
        headers=duty_headers,
        json={"grievance_id": fx["other_owner_id"], "review_type": "LOW_CONFIDENCE"},
    ).status_code == 403

    # Officer without department: empty list, 403 on decision & create
    _as_profile(fx["no_dept_officer_id"], "officer")
    try:
        empty = client.get("/api/v1/reviews")
        assert empty.status_code == 200
        assert empty.json()["data"]["items"] == []
        assert client.post(
            f"/api/v1/reviews/{rv['normal_review_id']}/decision",
            json={"decision": "APPROVED"},
        ).status_code == 403
        assert client.post(
            "/api/v1/reviews",
            json={"grievance_id": fx["normal_id"]},
        ).status_code == 403
    finally:
        _clear_profile_override()

    # Senior officer with can_review_sensitive in dept_a: sees and decides sensitive review
    senior_list = client.get("/api/v1/reviews", headers=senior_headers)
    assert senior_list.status_code == 200
    senior_review_ids = {item["review_id"] for item in senior_list.json()["data"]["items"]}
    assert rv["sensitive_review_id"] in senior_review_ids
    assert rv["other_dept_review_id"] not in senior_review_ids

    assert client.post(
        f"/api/v1/reviews/{rv['sensitive_review_id']}/decision",
        headers=senior_headers,
        json={"decision": "MODIFIED", "notes": "senior review completed"},
    ).status_code == 200

    # Admin sees all reviews and can decide other department review
    admin_list = client.get("/api/v1/reviews", headers=admin_headers)
    assert admin_list.status_code == 200
    admin_review_ids = {item["review_id"] for item in admin_list.json()["data"]["items"]}
    assert {
        rv["normal_review_id"],
        rv["sensitive_review_id"],
        rv["other_dept_review_id"],
    }.issubset(admin_review_ids)
    assert client.post(
        f"/api/v1/reviews/{rv['other_dept_review_id']}/decision",
        headers=admin_headers,
        json={"decision": "INFO_REQUESTED"},
    ).status_code == 200


# ---------------------------------------------------------------------------
# Unit 5: Socket.IO room authorization & enter_room enforcement
# ---------------------------------------------------------------------------


def test_socketio_room_authorization_and_enter_room(isolated_test_environment, monkeypatch):
    """Socket.IO join_room enforces strict ownership/role/department/sensitivity checks."""
    import asyncio
    from uuid import uuid4

    from app import main as app_main
    from app.realtime.rooms import is_room_authorized

    fx = _seed_grievance_fixtures(isolated_test_environment)

    owner_id = "00000000-0000-0000-0000-000000000001"
    duty_id = "00000000-0000-0000-0000-000000000002"
    senior_id = "00000000-0000-0000-0000-000000000003"
    admin_id = "00000000-0000-0000-0000-000000000004"

    citizen = {"profile_id": owner_id, "role": "citizen"}
    missing_citizen = {"profile_id": str(uuid4()), "role": "citizen"}
    duty = {"profile_id": duty_id, "role": "officer"}
    senior = {"profile_id": senior_id, "role": "officer"}
    no_dept = {"profile_id": str(fx["no_dept_officer_id"]), "role": "officer"}
    admin = {"profile_id": admin_id, "role": "admin"}

    async def _run():
        # citizen:<id> room
        assert await is_room_authorized(f"citizen:{owner_id}", citizen) is True
        assert await is_room_authorized(f"citizen:{uuid4()}", citizen) is False
        assert await is_room_authorized(f"citizen:{owner_id}", duty) is False
        assert await is_room_authorized(f"citizen:{owner_id}", admin) is True

        # staff:<id> room
        assert await is_room_authorized(f"staff:{duty_id}", duty) is True
        assert await is_room_authorized(f"staff:{senior_id}", duty) is False
        assert await is_room_authorized(f"staff:{owner_id}", citizen) is False
        assert await is_room_authorized(f"staff:{duty_id}", admin) is True

        # grievance:<id> room
        assert await is_room_authorized(f"grievance:{fx['normal_id']}", citizen) is True
        assert await is_room_authorized(f"grievance:{fx['other_owner_id']}", citizen) is False
        assert await is_room_authorized(f"grievance:{fx['normal_id']}", missing_citizen) is False
        assert await is_room_authorized(f"grievance:{fx['normal_id']}", duty) is True
        assert await is_room_authorized(f"grievance:{fx['sensitive_id']}", duty) is False
        assert await is_room_authorized(f"grievance:{fx['sensitive_id']}", senior) is True
        assert await is_room_authorized(f"grievance:{fx['other_owner_id']}", senior) is False
        assert await is_room_authorized(f"grievance:{fx['normal_id']}", no_dept) is False
        assert await is_room_authorized(f"grievance:{fx['sensitive_id']}", admin) is True

        # Unknown / malformed rooms always denied
        assert await is_room_authorized("admin:global", citizen) is False
        assert await is_room_authorized("unknown", admin) is False
        assert await is_room_authorized("grievance:not-a-uuid", admin) is False
        assert await is_room_authorized("", admin) is False

        # Verify main.join_room calls sio.enter_room ONLY when authorized
        entered: list[tuple[str, str]] = []
        session_state: dict = {"profile": citizen}

        async def _fake_get_session(sid):
            return session_state["profile"]

        async def _fake_enter_room(sid, room):
            entered.append((sid, room))

        monkeypatch.setattr(app_main.sio, "get_session", _fake_get_session)
        monkeypatch.setattr(app_main.sio, "enter_room", _fake_enter_room)

        res_denied = await app_main.join_room("sid-1", {"room": f"grievance:{fx['other_owner_id']}"})
        assert res_denied["ok"] is False
        assert entered == []

        res_allowed = await app_main.join_room("sid-1", {"room": f"grievance:{fx['normal_id']}"})
        assert res_allowed["ok"] is True
        assert entered == [("sid-1", f"grievance:{fx['normal_id']}")]

    asyncio.run(_run())
