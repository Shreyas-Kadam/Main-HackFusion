"""Phase 7 tests: notifications, incidents, officers, analytics, admin, and speech-to-text."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api.deps import get_db
from app.main import create_app
from app.models.audit import AuditLog
from app.models.grievance import Grievance
from app.models.incident import Incident
from app.models.notification import Notification
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_phase7_app_db(isolated_test_environment):
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_phase7(factory) -> dict:
    async def _run():
        now = datetime.now(UTC)
        async with factory() as session:
            depts = (await session.execute(select(Department))).scalars().all()
            dept_a, dept_b = depts[0], depts[1]

            citizen_id = UUID("00000000-0000-0000-0000-000000000001")
            duty_id = UUID("00000000-0000-0000-0000-000000000002")
            senior_id = UUID("00000000-0000-0000-0000-000000000003")
            admin_id = UUID("00000000-0000-0000-0000-000000000004")
            other_officer_id = uuid4()

            for uid, email in (
                (citizen_id, "citizen@demo.in"),
                (duty_id, "officer@demo.in"),
                (senior_id, "senior@demo.in"),
                (admin_id, "admin@demo.in"),
                (other_officer_id, "other-p7@demo.in"),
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
                Profile(id=citizen_id, email="citizen@demo.in", display_name="Citizen", role="citizen", email_verified_at=now),
                CitizenProfile(id=citizen_id, profile_id=citizen_id, phone_e164="+919999999999", phone_verified_at=now),
                Profile(id=duty_id, email="officer@demo.in", display_name="Duty", role="officer", email_verified_at=now),
                OfficerProfile(id=duty_id, profile_id=duty_id, department_id=dept_a.id, can_review_sensitive=False, officer_level="duty"),
                Profile(id=senior_id, email="senior@demo.in", display_name="Senior", role="officer", email_verified_at=now),
                OfficerProfile(id=senior_id, profile_id=senior_id, department_id=dept_a.id, can_review_sensitive=True, officer_level="senior"),
                Profile(id=other_officer_id, email="other-p7@demo.in", display_name="DeptB", role="officer", email_verified_at=now),
                OfficerProfile(id=other_officer_id, profile_id=other_officer_id, department_id=dept_b.id, can_review_sensitive=True, officer_level="senior"),
                Profile(id=admin_id, email="admin@demo.in", display_name="Admin", role="admin", email_verified_at=now),
            ])
            await session.flush()

            g_normal = Grievance(
                tracking_no=f"HF-P7N-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Normal pothole",
                status="ASSIGNED",
                workflow_state="AUTO_ASSIGNED",
                current_department_id=dept_a.id,
                sensitive=False,
                sla_due_at=now - timedelta(days=1),
            )
            g_sens = Grievance(
                tracking_no=f"HF-P7S-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Sensitive case",
                status="IN_REVIEW",
                workflow_state="HUMAN_REVIEW_PENDING",
                current_department_id=dept_a.id,
                sensitive=True,
            )
            inc = Incident(title="MG Road Cluster", category_id="C001", taluka="Nanded", locality="MG Road")
            n_citizen = Notification(
                recipient_profile_id=citizen_id,
                event_type="grievance:updated",
                title="Status updated",
                body="Your grievance is assigned.",
            )
            n_officer = Notification(
                recipient_profile_id=duty_id,
                event_type="queue:new",
                title="New assignment",
                body="A grievance was assigned to your queue.",
            )
            audit = AuditLog(
                actor_type="SYSTEM",
                action="phase7_seed",
                entity_type="grievance",
                entity_id=str(g_normal.id),
                outcome="SUCCESS",
            )
            session.add_all([g_normal, g_sens, inc, n_citizen, n_officer, audit])
            await session.commit()

            return {
                "dept_a_id": str(dept_a.id),
                "dept_b_id": str(dept_b.id),
                "g_normal_id": str(g_normal.id),
                "g_sens_id": str(g_sens.id),
                "incident_id": str(inc.id),
                "n_citizen_id": str(n_citizen.id),
                "n_officer_id": str(n_officer.id),
            }

    return asyncio.run(_run())


def test_notifications_scoped_and_mark_read(isolated_test_environment):
    fx = _seed_phase7(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    c_resp = client.get("/api/v1/notifications", headers=citizen_h)
    assert c_resp.status_code == 200
    c_ids = {i["notification_id"] for i in c_resp.json()["data"]["items"]}
    assert fx["n_citizen_id"] in c_ids
    assert fx["n_officer_id"] not in c_ids

    # Cannot mark another user's notification read
    assert client.post(f"/api/v1/notifications/{fx['n_officer_id']}/read", headers=citizen_h).status_code == 403
    assert client.post("/api/v1/notifications/not-a-uuid/read", headers=citizen_h).status_code == 400

    # Owner marks own notification read
    ok = client.post(f"/api/v1/notifications/{fx['n_citizen_id']}/read", headers=citizen_h)
    assert ok.status_code == 200
    assert ok.json()["data"]["read_at"] is not None

    # Officer reads own notification
    o_resp = client.get("/api/v1/notifications", headers=duty_h)
    assert fx["n_officer_id"] in {i["notification_id"] for i in o_resp.json()["data"]["items"]}


def test_incidents_auth_link_and_unlink(isolated_test_environment):
    fx = _seed_phase7(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    assert client.get("/api/v1/incidents", headers=citizen_h).status_code == 403
    assert client.post(
        f"/api/v1/incidents/{fx['incident_id']}/link",
        headers=citizen_h,
        json={"grievance_id": fx["g_normal_id"]},
    ).status_code == 403

    inc_list = client.get("/api/v1/incidents", headers=duty_h)
    assert inc_list.status_code == 200
    assert fx["incident_id"] in {i["incident_id"] for i in inc_list.json()["data"]["items"]}

    linked = client.post(
        f"/api/v1/incidents/{fx['incident_id']}/link",
        headers=duty_h,
        json={"grievance_id": fx["g_normal_id"]},
    )
    assert linked.status_code == 200
    assert linked.json()["data"]["grievance_count"] == 1

    unlinked = client.post(
        f"/api/v1/incidents/{fx['incident_id']}/unlink",
        headers=duty_h,
        json={"grievance_id": fx["g_normal_id"]},
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["data"]["grievance_count"] == 0


def test_officers_directory_department_scoped(isolated_test_environment):
    fx = _seed_phase7(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    admin_h = {"Authorization": "Bearer mock-admin-token"}

    assert client.get("/api/v1/officers", headers=citizen_h).status_code == 403

    duty_resp = client.get("/api/v1/officers", headers=duty_h)
    assert duty_resp.status_code == 200
    duty_depts = {o["department_id"] for o in duty_resp.json()["data"]["items"]}
    assert duty_depts == {fx["dept_a_id"]}

    admin_resp = client.get("/api/v1/officers", headers=admin_h)
    assert admin_resp.status_code == 200
    admin_depts = {o["department_id"] for o in admin_resp.json()["data"]["items"]}
    assert {fx["dept_a_id"], fx["dept_b_id"]}.issubset(admin_depts)


def test_analytics_and_admin_real_persisted_data(isolated_test_environment):
    _seed_phase7(isolated_test_environment)
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    admin_h = {"Authorization": "Bearer mock-admin-token"}

    # Duty officer excludes sensitive grievance from analytics count
    duty_stats = client.get("/api/v1/analytics/summary", headers=duty_h)
    assert duty_stats.status_code == 200
    assert duty_stats.json()["total_grievances"] == 1
    assert duty_stats.json()["breached_sla"] == 1

    # Admin sees real persisted counts, users, and audit logs
    dash = client.get("/api/v1/admin/dashboard", headers=admin_h)
    assert dash.status_code == 200
    assert dash.json()["total_grievances"] == 2
    assert dash.json()["sensitive_grievances"] == 1
    assert dash.json()["total_users"] == 5

    users = client.get("/api/v1/admin/users", headers=admin_h)
    assert users.status_code == 200
    assert len(users.json()["items"]) == 5

    audits = client.get("/api/v1/admin/audit-logs", headers=admin_h)
    assert audits.status_code == 200
    assert len(audits.json()["items"]) >= 1


def test_transcribe_validation_and_error_handling(monkeypatch):
    citizen_h = {"Authorization": "Bearer mock-dev-token"}

    # Unauthenticated -> 401
    assert client.post("/api/v1/intake/transcribe", files={"file": ("a.webm", b"abc", "audio/webm")}).status_code == 401

    # Unsupported MIME -> 400
    bad_mime = client.post(
        "/api/v1/intake/transcribe",
        headers=citizen_h,
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert bad_mime.status_code == 400

    # Empty file -> 400
    empty = client.post(
        "/api/v1/intake/transcribe",
        headers=citizen_h,
        files={"file": ("a.webm", b"", "audio/webm")},
    )
    assert empty.status_code == 400

    # Valid mock audio -> 200 with metadata
    ok = client.post(
        "/api/v1/intake/transcribe",
        headers=citizen_h,
        files={"file": ("complaint.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert ok.status_code == 200
    data = ok.json()["data"]
    assert data["transcript"]
    assert data["provider"] == "mock"
    assert data["size_bytes"] == len(b"fake-audio-bytes")

    # Provider error -> 502 (never silent empty success)
    import app.llm.speech_to_text as stt_mod

    async def _fail_stt(*_args, **_kwargs):
        raise stt_mod.TranscriptionError("provider_timeout")

    monkeypatch.setattr(stt_mod, "transcribe_audio", _fail_stt)
    err = client.post(
        "/api/v1/intake/transcribe",
        headers=citizen_h,
        files={"file": ("complaint.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert err.status_code == 502


def test_phase7_loopholes_and_e2e_boundaries(isolated_test_environment):
    """Verify Phase 7 loopholes stay closed: no phantom unlink audit, bounded upload, admin RBAC."""
    fx = _seed_phase7(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    # 1. Unlinking a grievance NOT linked to the incident must not write a phantom audit entry
    async def _count_unlink_audits() -> int:
        async with isolated_test_environment() as session:
            rows = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.action == "unlink_incident",
                        AuditLog.entity_id == fx["g_normal_id"],
                    )
                )
            ).scalars().all()
            return len(rows)

    before = asyncio.run(_count_unlink_audits())
    resp = client.post(
        f"/api/v1/incidents/{fx['incident_id']}/unlink",
        headers=duty_h,
        json={"grievance_id": fx["g_normal_id"]},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["was_linked"] is False
    assert asyncio.run(_count_unlink_audits()) == before

    # 2. Duty officer cannot link a sensitive grievance to an incident
    assert client.post(
        f"/api/v1/incidents/{fx['incident_id']}/link",
        headers=duty_h,
        json={"grievance_id": fx["g_sens_id"]},
    ).status_code == 403

    # 3. Citizen and officer denied on admin endpoints
    for h in (citizen_h, duty_h):
        assert client.get("/api/v1/admin/dashboard", headers=h).status_code == 403
        assert client.get("/api/v1/admin/users", headers=h).status_code == 403
        assert client.get("/api/v1/admin/audit-logs", headers=h).status_code == 403

    # 4. Oversized audio upload rejected with 413
    from app.api.v1 import intake as intake_mod

    too_big = b"a" * (intake_mod._MAX_AUDIO_BYTES + 1)
    big_resp = client.post(
        "/api/v1/intake/transcribe",
        headers=citizen_h,
        files={"file": ("huge.webm", too_big, "audio/webm")},
    )
    assert big_resp.status_code == 413
