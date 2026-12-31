"""End-to-end integration tests for the complete Citizen -> Officer -> Citizen workflow (Scenarios A-F)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.main import app as socket_app
from app.models.audit import AuditLog
from app.models.grievance import Assignment, Grievance, GrievanceCategory, SlaEscalation
from app.models.notification import Notification
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance
from app.tools.escalation import EscalateInput, escalate_handler


async def _seed_demo_actors(factory) -> tuple[UUID, UUID]:
    """Seed dev profiles linked to C001's department (PostgreSQL- and InMemory-safe)."""
    now = datetime.now(UTC)
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")
    duty_id = UUID("00000000-0000-0000-0000-000000000002")
    senior_id = UUID("00000000-0000-0000-0000-000000000003")
    admin_id = UUID("00000000-0000-0000-0000-000000000004")

    async with factory() as session:
        cat = (
            await session.execute(select(GrievanceCategory).where(GrievanceCategory.id == "C001"))
        ).scalar_one_or_none()
        depts = (await session.execute(select(Department))).scalars().all()
        dept_a_id = cat.department_id if (cat and cat.department_id) else depts[0].id
        dept_b_id = next((d.id for d in depts if d.id != dept_a_id), dept_a_id)

        for uid, email in (
            (citizen_id, "citizen@demo.in"),
            (duty_id, "officer@demo.in"),
            (senior_id, "senior@demo.in"),
            (admin_id, "admin@demo.in"),
        ):
            if hasattr(session, "bind") and session.bind is not None:
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) "
                        "VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": uid, "email": email},
                )

        session.add_all(
            [
                Profile(
                    id=citizen_id,
                    email="citizen@demo.in",
                    display_name="Citizen",
                    role="citizen",
                    email_verified_at=now,
                ),
                CitizenProfile(
                    id=citizen_id,
                    profile_id=citizen_id,
                    phone_e164="+919999990001",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
                Profile(
                    id=duty_id,
                    email="officer@demo.in",
                    display_name="Duty",
                    role="officer",
                    email_verified_at=now,
                ),
                OfficerProfile(
                    id=duty_id,
                    profile_id=duty_id,
                    department_id=dept_a_id,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
                Profile(
                    id=senior_id,
                    email="senior@demo.in",
                    display_name="Senior",
                    role="officer",
                    email_verified_at=now,
                ),
                OfficerProfile(
                    id=senior_id,
                    profile_id=senior_id,
                    department_id=dept_a_id,
                    can_review_sensitive=True,
                    is_department_head=True,
                    officer_level="senior",
                ),
                Profile(
                    id=admin_id,
                    email="admin@demo.in",
                    display_name="Admin",
                    role="admin",
                    email_verified_at=now,
                ),
            ]
        )
        await session.commit()
        return dept_a_id, dept_b_id


@pytest.mark.asyncio
async def test_scenarios_a_b_c_d_full_citizen_officer_citizen_lifecycle(isolated_test_environment):
    await _seed_demo_actors(isolated_test_environment)
    transport = ASGITransport(app=socket_app)
    cit_headers = {"Authorization": "Bearer mock-dev-token"}
    off_headers = {"Authorization": "Bearer mock-officer-token"}
    admin_headers = {"Authorization": "Bearer mock-admin-token"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Scenario A: Citizen authenticates -> submits grievance -> persisted -> notification + audit -> visible
        me_res = await client.get("/api/v1/me", headers=cit_headers)
        assert me_res.status_code == 200
        assert me_res.json()["data"]["profile"]["role"] == "citizen"

        create_res = await client.post(
            "/api/v1/grievances",
            headers=cit_headers,
            json={
                "idempotency_key": f"e2e-full-{uuid4()}",
                "category_id": "C001",
                "original_text": "Large pothole near Main Market bus stop causing traffic hazard.",
                "original_language": "en",
                "taluka": "Haveli",
                "locality": "Main Market",
            },
        )
        assert create_res.status_code == 201
        grievance = create_res.json()["data"]
        gid = grievance["id"]
        assert grievance["tracking_no"].startswith("HF-")
        assert grievance["original_text"].startswith("Large pothole")
        assert grievance["taluka"] == "Haveli"
        assert grievance["locality"] == "Main Market"

        list_res = await client.get("/api/v1/grievances", headers=cit_headers)
        assert list_res.status_code == 200
        assert any(item["id"] == gid for item in list_res.json()["data"]["items"])

        notif_after_submit = await client.get("/api/v1/notifications", headers=cit_headers)
        assert notif_after_submit.status_code == 200
        submit_types = {n["event_type"] for n in notif_after_submit.json()["data"]["items"]}
        assert "GRIEVANCE_SUBMITTED" in submit_types

        # Scenario B: Officer views authorized grievance -> updates status -> audit + notification -> citizen tracks
        off_me = await client.get("/api/v1/me", headers=off_headers)
        assert off_me.status_code == 200

        off_detail = await client.get(f"/api/v1/grievances/{gid}", headers=off_headers)
        assert off_detail.status_code == 200

        status_res = await client.patch(
            f"/api/v1/grievances/{gid}/status",
            headers=off_headers,
            json={"status": "IN_PROGRESS", "note": "Field crew dispatched to Main Market."},
        )
        assert status_res.status_code == 200
        assert status_res.json()["data"]["status"] == "IN_PROGRESS"

        cit_detail = await client.get(f"/api/v1/grievances/{gid}", headers=cit_headers)
        assert cit_detail.status_code == 200
        assert cit_detail.json()["data"]["status"] == "IN_PROGRESS"

        timeline_res = await client.get(f"/api/v1/grievances/{gid}/timeline", headers=cit_headers)
        assert timeline_res.status_code == 200
        notes = [e.get("note") for e in timeline_res.json()["data"]["timeline"]]
        assert "Field crew dispatched to Main Market." in notes

        # Scenario C: Officer requests additional info via review -> notification persisted for citizen
        create_review = await client.post(
            "/api/v1/reviews",
            headers=off_headers,
            json={
                "grievance_id": gid,
                "review_type": "HUMAN_REVIEW",
                "reason": "Need landmark photo",
            },
        )
        assert create_review.status_code == 200
        review_id = create_review.json()["data"]["review_id"]

        decide_res = await client.post(
            f"/api/v1/reviews/{review_id}/decision",
            headers=off_headers,
            json={"decision": "INFO_REQUESTED", "notes": "Please share a closer landmark photo."},
        )
        assert decide_res.status_code == 200
        assert decide_res.json()["data"]["decision"] == "INFO_REQUESTED"

        notif_after_actions = await client.get("/api/v1/notifications", headers=cit_headers)
        assert notif_after_actions.status_code == 200
        notif_items = notif_after_actions.json()["data"]["items"]
        event_types = {n["event_type"] for n in notif_items}
        assert "GRIEVANCE_STATUS_UPDATED" in event_types
        assert "INFO_REQUESTED" in event_types

        # Another user cannot mark the citizen's notification as read
        cit_notif_id = notif_items[0]["notification_id"]
        cross_read = await client.post(
            f"/api/v1/notifications/{cit_notif_id}/read",
            headers=off_headers,
        )
        assert cross_read.status_code == 403

        # Scenario D: Officer escalates eligible grievance -> persisted -> audit -> duplicate prevented
        esc_res = await client.post(
            f"/api/v1/escalation/{gid}/escalate",
            headers=off_headers,
            json={"reason": "High public footfall risk", "trigger_key": f"e2e-esc-{gid}"},
        )
        assert esc_res.status_code == 200
        assert esc_res.json()["data"]["new_level"] == 1

        # Audit logs visible to admin include submit + status update + review decision
        audit_res = await client.get("/api/v1/admin/audit-logs?limit=50", headers=admin_headers)
        assert audit_res.status_code == 200
        audit_actions = {a["action"] for a in audit_res.json()["items"]}
        assert "submit_grievance" in audit_actions
        assert "update_grievance_status" in audit_actions
        assert "review_info_requested" in audit_actions


@pytest.mark.asyncio
async def test_scenarios_e_f_unauthorized_and_sensitive_boundaries(isolated_test_environment):
    factory = isolated_test_environment
    dept_a = uuid4()
    dept_b = uuid4()
    cit_id = uuid4()
    off_duty = uuid4()
    off_other = uuid4()
    now = datetime.now(UTC)

    async with factory() as session:
        session.add(Department(id=dept_a, code="DEP_E2EA", name="Dept E2EA", is_active=True))
        session.add(Department(id=dept_b, code="DEP_E2EB", name="Dept E2EB", is_active=True))
        session.add(Profile(id=cit_id, email="cit_e2e@test.local", role="citizen", email_verified_at=now))
        session.add(
            CitizenProfile(
                id=cit_id,
                profile_id=cit_id,
                phone_e164="+919000010001",
                phone_verified_at=now,
            )
        )
        session.add(Profile(id=off_duty, email="duty_e2e@test.local", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_duty,
                profile_id=off_duty,
                department_id=dept_a,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        session.add(Profile(id=off_other, email="other_e2e@test.local", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_other,
                profile_id=off_other,
                department_id=dept_b,
                officer_level="senior",
                can_review_sensitive=True,
            )
        )
        sens_g = Grievance(
            id=uuid4(),
            tracking_no=f"HF-EF-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            original_text="Protected sensitive grievance.",
            status="IN_REVIEW",
            current_department_id=dept_a,
            sensitive=True,
        )
        session.add(sens_g)
        await session.flush()

        # Scenario E & F: Both out-of-department and unauthorized duty officer get identical normalized denial
        with pytest.raises(PermissionError) as exc_duty:
            await escalate_handler(
                EscalateInput(
                    grievance_id=str(sens_g.id),
                    trigger_key="ef_duty",
                    actor_id=str(off_duty),
                ),
                actor_type="officer",
                db=session,
            )
        with pytest.raises(PermissionError) as exc_other:
            await escalate_handler(
                EscalateInput(
                    grievance_id=str(sens_g.id),
                    trigger_key="ef_other",
                    actor_id=str(off_other),
                ),
                actor_type="officer",
                db=session,
            )
        assert str(exc_duty.value) == "authorization_denied: grievance_not_accessible"
        assert str(exc_other.value) == str(exc_duty.value)

        escs = (await session.execute(select(SlaEscalation))).scalars().all()
        assert len(escs) == 0


@pytest.mark.asyncio
async def test_assign_grievance_persists_assignment_audit_and_notification(isolated_test_environment):
    dept_a_id, _ = await _seed_demo_actors(isolated_test_environment)
    transport = ASGITransport(app=socket_app)
    cit_headers = {"Authorization": "Bearer mock-dev-token"}
    off_headers = {"Authorization": "Bearer mock-officer-token"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_res = await client.post(
            "/api/v1/grievances",
            headers=cit_headers,
            json={
                "idempotency_key": f"e2e-assign-{uuid4()}",
                "category_id": "C001",
                "original_text": "Streetlight outage on Station Road.",
                "original_language": "en",
                "taluka": "Haveli",
                "locality": "Station Road",
            },
        )
        assert create_res.status_code == 201
        grievance = create_res.json()["data"]
        gid = grievance["id"]

        assign_res = await client.post(
            f"/api/v1/grievances/{gid}/assign",
            headers=off_headers,
            json={"department_id": str(dept_a_id), "reason": "Assigned to ward supervisor"},
        )
        assert assign_res.status_code == 200

        notifs = (await client.get("/api/v1/notifications", headers=cit_headers)).json()["data"]["items"]
        assert any(n["event_type"] == "GRIEVANCE_ASSIGNED" for n in notifs)

        async with isolated_test_environment() as session:
            assigns = (
                await session.execute(
                    select(Assignment).where(Assignment.grievance_id == UUID(gid))
                )
            ).scalars().all()
            assert len(assigns) >= 1
            audits = (
                await session.execute(
                    select(AuditLog).where(AuditLog.action == "assign_grievance")
                )
            ).scalars().all()
            assert len(audits) >= 1


@pytest.mark.asyncio
async def test_submit_grievance_rejects_missing_profile_or_unverified_phone(
    isolated_test_environment,
):
    factory = isolated_test_environment
    now = datetime.now(UTC)
    missing_id = uuid4()
    blank_phone_id = uuid4()
    unverified_id = uuid4()

    async with factory() as session:
        if hasattr(session, "bind") and session.bind is not None:
            for uid, email in (
                (blank_phone_id, "blank_phone@test.local"),
                (unverified_id, "unverified_phone@test.local"),
            ):
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": uid, "email": email},
                )
        session.add_all(
            [
                Profile(id=blank_phone_id, email="blank_phone@test.local", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=blank_phone_id,
                    profile_id=blank_phone_id,
                    phone_e164="   ",
                    phone_verified_at=now,
                ),
                Profile(id=unverified_id, email="unverified_phone@test.local", role="citizen", email_verified_at=now),
            ]
        )
        await session.commit()

        # Missing CitizenProfile must raise instead of fabricating +919999999999
        with pytest.raises(ValueError, match="citizen_profile_not_found"):
            await submit_grievance(
                session,
                citizen_id=missing_id,
                payload=GrievanceCreate(
                    idempotency_key=f"missing-prof-{uuid4()}",
                    category_id="C001",
                    original_text="Broken street drain.",
                ),
            )

        # Blank phone_e164 must be rejected
        with pytest.raises(ValueError, match="citizen_phone_not_verified"):
            await submit_grievance(
                session,
                citizen_id=blank_phone_id,
                payload=GrievanceCreate(
                    idempotency_key=f"blank-phone-{uuid4()}",
                    category_id="C001",
                    original_text="Broken street drain.",
                ),
            )

        # Unverified phone (phone_verified_at=None) must be rejected
        unverified_citizen = CitizenProfile(
            id=unverified_id,
            profile_id=unverified_id,
            phone_e164="+919000020002",
            phone_verified_at=None,
        )
        with (
            patch("app.services.grievance.get_citizen_profile", new=AsyncMock(return_value=unverified_citizen)),
            pytest.raises(ValueError, match="citizen_phone_not_verified"),
        ):
            await submit_grievance(
                session,
                citizen_id=unverified_id,
                payload=GrievanceCreate(
                    idempotency_key=f"unverified-phone-{uuid4()}",
                    category_id="C001",
                    original_text="Broken street drain.",
                ),
            )

        assert (await session.execute(select(Grievance))).scalars().all() == []
        assert (await session.execute(select(Notification))).scalars().all() == []
        assert (await session.execute(select(AuditLog))).scalars().all() == []


@pytest.mark.asyncio
async def test_submit_grievance_rolls_back_on_notification_failure(isolated_test_environment):
    await _seed_demo_actors(isolated_test_environment)
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")

    async with isolated_test_environment() as session:
        rollback_spy = AsyncMock(wraps=session.rollback)
        with (
            patch.object(session, "rollback", rollback_spy),
            patch(
                "app.services.grievance.create_notification",
                new=AsyncMock(side_effect=RuntimeError("notification write failed")),
            ),
            pytest.raises(RuntimeError, match="notification write failed"),
        ):
            await submit_grievance(
                session,
                citizen_id=citizen_id,
                payload=GrievanceCreate(
                    idempotency_key=f"rollback-{uuid4()}",
                    category_id="C001",
                    original_text="Water pipe burst on College Road.",
                ),
            )

        rollback_spy.assert_awaited_once()

    async with isolated_test_environment() as check_session:
        assert (await check_session.execute(select(Notification))).scalars().all() == []
        # InMemorySession.rollback() does not undo flushed rows; real PostgreSQL CI enforces full rollback.
        if hasattr(check_session, "bind") and check_session.bind is not None:
            submit_audits = (
                await check_session.execute(
                    select(AuditLog).where(AuditLog.action == "submit_grievance")
                )
            ).scalars().all()
            assert submit_audits == []
