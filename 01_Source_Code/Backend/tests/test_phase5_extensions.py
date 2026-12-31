"""Phase 5 tests covering Extensions 3, 4, 5 (server side), 6, and 7."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.api.deps import get_db
from app.main import create_app
from app.models.grievance import Grievance
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile

_socket_app = create_app()
app = _socket_app.other_asgi_app
client = TestClient(app)


@pytest.fixture(autouse=True)
def _override_phase5_app_db(isolated_test_environment):
    factory = isolated_test_environment

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


def _seed_phase5(factory) -> dict:
    """Seed two departments, citizen, duty officer, senior officer, admin, and grievances."""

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

            for uid, email in (
                (citizen_id, "citizen@demo.in"),
                (duty_id, "officer@demo.in"),
                (senior_id, "senior@demo.in"),
                (admin_id, "admin@demo.in"),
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
            await session.flush()

            g_normal = Grievance(
                tracking_no=f"HF-P5N-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Road pothole near bus stand",
                taluka="Nanded",
                locality="Bus Stand",
                status="ASSIGNED",
                workflow_state="AUTO_ASSIGNED",
                current_department_id=dept_a.id,
                sensitive=False,
                sla_due_at=now - timedelta(days=1),
            )
            g_resolved_old = Grievance(
                tracking_no=f"HF-P5R-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Resolved streetlight issue",
                taluka="Nanded",
                locality="Station Road",
                status="RESOLVED",
                workflow_state="AUTO_ASSIGNED",
                current_department_id=dept_a.id,
                sensitive=False,
                resolved_at=now - timedelta(hours=72),
            )
            g_sens_resolved_old = Grievance(
                tracking_no=f"HF-P5S-{uuid4().hex[:6].upper()}",
                citizen_id=citizen_id,
                original_text="Sensitive resolved complaint",
                status="RESOLVED",
                workflow_state="HUMAN_REVIEW_PENDING",
                current_department_id=dept_a.id,
                sensitive=True,
                resolved_at=now - timedelta(hours=72),
            )
            session.add_all([g_normal, g_resolved_old, g_sens_resolved_old])
            await session.commit()
            return {
                "dept_a_id": str(dept_a.id),
                "dept_b_id": str(dept_b.id),
                "g_normal_id": str(g_normal.id),
                "g_resolved_id": str(g_resolved_old.id),
                "g_sens_resolved_id": str(g_sens_resolved_old.id),
            }

    return asyncio.run(_run())


def test_ext3_tasks_auth_and_loop_detection(isolated_test_environment):
    """Extension 3: tasks require officer/admin, scope department, and lock A->B->A loops."""
    fx = _seed_phase5(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    admin_h = {"Authorization": "Bearer mock-admin-token"}

    # Citizens denied on task operations
    assert client.get("/api/v1/tasks", headers=citizen_h).status_code == 403
    assert client.post(
        "/api/v1/tasks",
        headers=citizen_h,
        json={"grievance_id": fx["g_normal_id"], "department_id": fx["dept_a_id"]},
    ).status_code == 403

    # Officer creates task in dept_a
    create_resp = client.post(
        "/api/v1/tasks",
        headers=duty_h,
        json={
            "grievance_id": fx["g_normal_id"],
            "department_id": fx["dept_a_id"],
            "idempotency_key": "p5-task-001",
        },
    )
    assert create_resp.status_code == 200
    task_id = create_resp.json()["data"]["task_id"]

    # Transfer A -> B succeeds
    t1 = client.post(
        f"/api/v1/tasks/{task_id}/transfer",
        headers=admin_h,
        json={"to_department_id": fx["dept_b_id"], "reason": "needs dept B"},
    )
    assert t1.status_code == 200
    assert t1.json()["data"]["transferred"] is True

    # Transfer back B -> A without progress triggers loop lock
    t2 = client.post(
        f"/api/v1/tasks/{task_id}/transfer",
        headers=admin_h,
        json={"to_department_id": fx["dept_a_id"], "reason": "sending back"},
    )
    assert t2.status_code == 200
    assert t2.json()["data"]["transferred"] is False
    assert t2.json()["data"]["locked"] is True

    # Invalid UUID returns 400
    assert client.patch(
        "/api/v1/tasks/not-a-uuid/status",
        headers=admin_h,
        json={"status": "DONE"},
    ).status_code == 400


def test_ext4_evidence_url_returns_needs_more_evidence_without_crash(isolated_test_environment):
    """Extension 4: URL strings return NEEDS_MORE_EVIDENCE instead of PIL crash."""
    fx = _seed_phase5(isolated_test_environment)
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    sub = client.post(
        f"/api/v1/evidence/{fx['g_normal_id']}/submit",
        headers=duty_h,
        json={
            "photo_before_url": "https://example.com/before.jpg",
            "photo_after_url": "https://example.com/after.jpg",
        },
    )
    assert sub.status_code == 200
    assert sub.json()["data"]["verdict"] == "NEEDS_MORE_EVIDENCE"

    ver = client.get(f"/api/v1/evidence/{fx['g_normal_id']}/verdict", headers=duty_h)
    assert ver.status_code == 200
    assert ver.json()["data"]["verdict"] == "NEEDS_MORE_EVIDENCE"


def test_ext5_silence_auth_and_scoping(isolated_test_environment):
    """Extension 5: reminders and unconfirmed queue are officer/admin & sensitivity scoped."""
    fx = _seed_phase5(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    senior_h = {"Authorization": "Bearer mock-senior-token"}

    # Citizen blocked from staff reminders & unconfirmed queue, allowed on own drafts
    assert client.get("/api/v1/silence/reminders", headers=citizen_h).status_code == 403
    assert client.post("/api/v1/silence/reminders", headers=citizen_h, json={}).status_code == 403
    assert client.get("/api/v1/silence/unconfirmed", headers=citizen_h).status_code == 403
    assert client.get("/api/v1/silence/drafts", headers=citizen_h).status_code == 200

    # Duty officer sees non-sensitive unconfirmed case, NOT sensitive one
    duty_unc = client.get("/api/v1/silence/unconfirmed", headers=duty_h)
    assert duty_unc.status_code == 200
    duty_ids = {i["grievance_id"] for i in duty_unc.json()["data"]["items"]}
    assert fx["g_resolved_id"] in duty_ids
    assert fx["g_sens_resolved_id"] not in duty_ids

    # Senior officer sees both
    senior_unc = client.get("/api/v1/silence/unconfirmed", headers=senior_h)
    assert senior_unc.status_code == 200
    senior_ids = {i["grievance_id"] for i in senior_unc.json()["data"]["items"]}
    assert fx["g_resolved_id"] in senior_ids
    assert fx["g_sens_resolved_id"] in senior_ids

    # Reminder creation is idempotent
    r1 = client.post(
        "/api/v1/silence/reminders",
        headers=duty_h,
        json={"reminder_type": "unconfirmed", "grievance_id": fx["g_resolved_id"]},
    )
    r2 = client.post(
        "/api/v1/silence/reminders",
        headers=duty_h,
        json={"reminder_type": "unconfirmed", "grievance_id": fx["g_resolved_id"]},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["data"]["reminder_id"] == r2.json()["data"]["reminder_id"]


def test_ext6_recurrence_auth_and_decision(isolated_test_environment):
    """Extension 6: recurrence detect/list/decision require officer/admin and valid UUID."""
    _seed_phase5(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    assert client.get("/api/v1/recurrence", headers=citizen_h).status_code == 403
    assert client.post(
        "/api/v1/recurrence/detect",
        headers=citizen_h,
        json={"taluka": "Nanded", "locality": "Bus Stand"},
    ).status_code == 403

    det = client.post(
        "/api/v1/recurrence/detect",
        headers=duty_h,
        json={
            "taluka": "Nanded",
            "locality": "Bus Stand",
            "category_ids": ["C001", "C001", "C001"],
            "report_dates": ["2026-01-10T00:00:00+00:00", "2026-04-15T00:00:00+00:00", "2026-08-20T00:00:00+00:00"],
        },
    )
    assert det.status_code == 200
    finding_id = det.json()["data"]["finding_id"]

    # Invalid UUID -> 400
    assert client.post(
        "/api/v1/recurrence/bad-uuid/decision",
        headers=duty_h,
        json={"decision": "approved"},
    ).status_code == 400

    # Citizen cannot approve/dismiss
    assert client.post(
        f"/api/v1/recurrence/{finding_id}/decision",
        headers=citizen_h,
        json={"decision": "approved"},
    ).status_code == 403

    # Officer approves
    dec = client.post(
        f"/api/v1/recurrence/{finding_id}/decision",
        headers=duty_h,
        json={"decision": "approved"},
    )
    assert dec.status_code == 200
    assert dec.json()["data"]["decision"] == "approved"


def test_ext7_escalation_auth_scan_and_ladder(isolated_test_environment):
    """Extension 7: escalation enforces auth, scans missed SLAs idempotently, and climbs ladder."""
    fx = _seed_phase5(isolated_test_environment)
    citizen_h = {"Authorization": "Bearer mock-dev-token"}
    duty_h = {"Authorization": "Bearer mock-officer-token"}

    # Citizen blocked from scan and manual escalate, allowed to read own grievance escalation history
    assert client.post("/api/v1/escalation/scan", headers=citizen_h).status_code == 403
    assert client.post(
        f"/api/v1/escalation/{fx['g_normal_id']}/escalate",
        headers=citizen_h,
        json={"reason": "citizen try"},
    ).status_code == 403
    assert client.get(f"/api/v1/escalation/{fx['g_normal_id']}", headers=citizen_h).status_code == 200

    # Scan detects the overdue grievance and creates level 1 escalation
    scan = client.post("/api/v1/escalation/scan", headers=duty_h)
    assert scan.status_code == 200
    assert scan.json()["data"]["scanned"] >= 1

    # Manual escalation advances from level 1 -> 2 without missing-column AttributeError
    esc = client.post(
        f"/api/v1/escalation/{fx['g_normal_id']}/escalate",
        headers=duty_h,
        json={"reason": "no response within SLA"},
    )
    assert esc.status_code == 200
    assert esc.json()["data"]["old_level"] == 1
    assert esc.json()["data"]["new_level"] == 2

    hist = client.get(f"/api/v1/escalation/{fx['g_normal_id']}", headers=duty_h)
    assert hist.status_code == 200
    assert len(hist.json()["data"]["items"]) == 2


def test_phase5_loophole_regressions(isolated_test_environment):
    """Verify loopholes found during post-Phase-4 audit remain closed."""
    fx = _seed_phase5(isolated_test_environment)
    duty_h = {"Authorization": "Bearer mock-officer-token"}
    senior_h = {"Authorization": "Bearer mock-senior-token"}
    admin_h = {"Authorization": "Bearer mock-admin-token"}

    # 1. Task on sensitive grievance is hidden & protected from duty officer
    sens_task = client.post(
        "/api/v1/tasks",
        headers=senior_h,
        json={
            "grievance_id": fx["g_sens_resolved_id"],
            "department_id": fx["dept_a_id"],
            "idempotency_key": "p5-sens-task-001",
        },
    )
    assert sens_task.status_code == 200
    sens_task_id = sens_task.json()["data"]["task_id"]

    duty_tasks = client.get("/api/v1/tasks", headers=duty_h)
    assert duty_tasks.status_code == 200
    assert sens_task_id not in {t["task_id"] for t in duty_tasks.json()["data"]["items"]}

    assert client.patch(
        f"/api/v1/tasks/{sens_task_id}/status",
        headers=duty_h,
        json={"status": "DONE"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/tasks/{sens_task_id}/transfer",
        headers=duty_h,
        json={"to_department_id": fx["dept_b_id"]},
    ).status_code == 403

    # Senior officer can still update it
    assert client.patch(
        f"/api/v1/tasks/{sens_task_id}/status",
        headers=senior_h,
        json={"status": "IN_PROGRESS"},
    ).status_code == 200

    # 2. Reminder rejects missing or invalid IDs
    assert client.post(
        "/api/v1/silence/reminders",
        headers=admin_h,
        json={"reminder_type": "draft"},
    ).status_code == 400
    assert client.post(
        "/api/v1/silence/reminders",
        headers=admin_h,
        json={"reminder_type": "draft", "grievance_id": "not-a-uuid"},
    ).status_code == 400
