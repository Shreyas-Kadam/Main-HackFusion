"""Regression tests for stabilization fixes: GrievanceDetail fields, tool auth/idempotency, Langfuse v5."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.main import app as socket_app
from app.models.audit import AuditLog
from app.models.grievance import Grievance, SlaEscalation
from app.models.notification import Notification
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.observability.langfuse_client import LangfuseClient
from app.tools.escalation import EscalateInput, escalate_handler
from app.tools.notification import SendNotificationInput, send_notification_handler


@pytest.mark.asyncio
async def test_grievance_detail_includes_original_text_and_location():
    transport = ASGITransport(app=socket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_res = await client.post(
            "/api/v1/grievances",
            headers={"Authorization": "Bearer mock-dev-token"},
            json={
                "idempotency_key": f"stab-detail-{uuid4()}",
                "category_id": "C001",
                "original_text": "Main road streetlight broken near bus stand.",
                "original_language": "en",
                "taluka": "Haveli",
                "locality": "Market Chowk",
            },
        )
        assert create_res.status_code == 201
        gid = create_res.json()["data"]["id"]

        detail_res = await client.get(
            f"/api/v1/grievances/{gid}",
            headers={"Authorization": "Bearer mock-dev-token"},
        )
        assert detail_res.status_code == 200
        data = detail_res.json()["data"]
        assert data["original_text"] == "Main road streetlight broken near bus stand."
        assert data["original_language"] == "en"
        assert data["taluka"] == "Haveli"
        assert data["locality"] == "Market Chowk"


@pytest.mark.asyncio
async def test_notification_recipient_and_actor_authorization(isolated_test_environment):
    factory = isolated_test_environment
    dept_a = uuid4()
    dept_b = uuid4()
    owner_cit = uuid4()
    other_cit = uuid4()
    off_a_duty = uuid4()
    off_a_senior = uuid4()
    off_b_duty = uuid4()
    now = datetime.now(UTC)

    async with factory() as session:
        session.add(Department(id=dept_a, code="DEP_A", name="Dept A", is_active=True))
        session.add(Department(id=dept_b, code="DEP_B", name="Dept B", is_active=True))
        session.add(Profile(id=owner_cit, email="owner@stab.test", role="citizen", email_verified_at=now))
        session.add(CitizenProfile(id=owner_cit, profile_id=owner_cit, phone_e164="+919000000001", phone_verified_at=now))
        session.add(Profile(id=other_cit, email="other@stab.test", role="citizen", email_verified_at=now))
        session.add(CitizenProfile(id=other_cit, profile_id=other_cit, phone_e164="+919000000002", phone_verified_at=now))
        session.add(Profile(id=off_a_duty, email="offa@stab.test", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_a_duty,
                profile_id=off_a_duty,
                department_id=dept_a,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        session.add(Profile(id=off_a_senior, email="senior@stab.test", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_a_senior,
                profile_id=off_a_senior,
                department_id=dept_a,
                officer_level="senior",
                can_review_sensitive=True,
            )
        )
        session.add(Profile(id=off_b_duty, email="offb@stab.test", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_b_duty,
                profile_id=off_b_duty,
                department_id=dept_b,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        normal_g = Grievance(
            id=uuid4(),
            tracking_no=f"HF-NORM-{uuid4().hex[:6]}",
            citizen_id=owner_cit,
            original_text="Broken pipe leaking water continuously.",
            status="ASSIGNED",
            current_department_id=dept_a,
            sensitive=False,
        )
        sensitive_g = Grievance(
            id=uuid4(),
            tracking_no=f"HF-SENS-{uuid4().hex[:6]}",
            citizen_id=owner_cit,
            original_text="Sensitive harassment complaint.",
            status="IN_REVIEW",
            current_department_id=dept_a,
            sensitive=True,
        )
        session.add(normal_g)
        session.add(sensitive_g)
        await session.flush()

        # Invalid UUID returns failure instead of fake success
        bad_notif = await send_notification_handler(
            SendNotificationInput(recipient_id="not-a-uuid", title="Hi", body="Body"),
            actor_type="system",
            db=session,
        )
        assert bad_notif["success"] is False
        assert bad_notif["error"] == "invalid_uuid"

        # Non-existent grievance returns failure
        missing_g = await send_notification_handler(
            SendNotificationInput(
                recipient_id=str(owner_cit),
                title="Missing",
                body="Grievance missing",
                grievance_id=str(uuid4()),
                actor_id="system",
            ),
            actor_type="system",
            db=session,
        )
        assert missing_g["success"] is False
        assert missing_g["error"] == "grievance_not_found"

        # Non-existent recipient denied
        with pytest.raises(PermissionError, match="recipient_profile_not_found"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(uuid4()),
                    title="Ghost",
                    body="No such user",
                    grievance_id=str(normal_g.id),
                    actor_id=str(off_a_duty),
                ),
                actor_type="officer",
                db=session,
            )

        # Unrelated citizen recipient denied
        with pytest.raises(PermissionError, match="unauthorized_notification_recipient"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(other_cit),
                    title="Leak",
                    body="Wrong citizen",
                    grievance_id=str(normal_g.id),
                    actor_id=str(off_a_duty),
                ),
                actor_type="officer",
                db=session,
            )

        # Out-of-department officer recipient denied
        with pytest.raises(PermissionError, match="unauthorized_notification_recipient"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(off_b_duty),
                    title="Leak",
                    body="Wrong dept",
                    grievance_id=str(normal_g.id),
                    actor_id=str(off_a_duty),
                ),
                actor_type="officer",
                db=session,
            )

        # Officer without grievance context denied
        with pytest.raises(PermissionError, match="grievance_required_for_officer_notification"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(other_cit),
                    title="Spam",
                    body="No grievance",
                    actor_id=str(off_a_duty),
                ),
                actor_type="officer",
                db=session,
            )

        # Duty officer cannot notify about sensitive grievance
        with pytest.raises(PermissionError, match="sensitive_review_permission_required"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(owner_cit),
                    title="Sensitive",
                    body="Restricted",
                    grievance_id=str(sensitive_g.id),
                    actor_id=str(off_a_duty),
                ),
                actor_type="officer",
                db=session,
            )

        # System cannot send sensitive grievance details to duty officer without sensitive permission
        with pytest.raises(PermissionError, match="sensitive_recipient_permission_required"):
            await send_notification_handler(
                SendNotificationInput(
                    recipient_id=str(off_a_duty),
                    title="Sensitive alert",
                    body="Restricted",
                    grievance_id=str(sensitive_g.id),
                    actor_id="system",
                ),
                actor_type="system",
                db=session,
            )

        # Authorized officer -> owning citizen succeeds
        ok_res = await send_notification_handler(
            SendNotificationInput(
                recipient_id=str(owner_cit),
                title="Status updated",
                body="Your grievance is assigned.",
                grievance_id=str(normal_g.id),
                actor_id=str(off_a_duty),
            ),
            actor_type="officer",
            db=session,
        )
        assert ok_res["success"] is True

        # Authorized system -> senior officer on sensitive grievance succeeds
        ok_sens = await send_notification_handler(
            SendNotificationInput(
                recipient_id=str(off_a_senior),
                title="Sensitive review needed",
                body="Case awaiting review.",
                grievance_id=str(sensitive_g.id),
                actor_id="system",
            ),
            actor_type="system",
            db=session,
        )
        assert ok_sens["success"] is True

        # Authorized system -> owning citizen succeeds
        ok_sys = await send_notification_handler(
            SendNotificationInput(
                recipient_id=str(owner_cit),
                title="Acknowledgement",
                body="Received.",
                grievance_id=str(normal_g.id),
                actor_id="system",
            ),
            actor_type="system",
            db=session,
        )
        assert ok_sys["success"] is True

        notifs = (await session.execute(select(Notification))).scalars().all()
        assert len(notifs) == 3


@pytest.mark.asyncio
async def test_escalation_idempotency_max_level_and_concurrency(isolated_test_environment):
    factory = isolated_test_environment
    dept_id = uuid4()
    cit_id = uuid4()
    off_id = uuid4()
    now = datetime.now(UTC)

    async with factory() as session:
        session.add(Department(id=dept_id, code="DEP_ESC", name="Esc Dept", is_active=True))
        session.add(Profile(id=cit_id, email="cit_esc@stab.test", role="citizen", email_verified_at=now))
        session.add(CitizenProfile(id=cit_id, profile_id=cit_id, phone_e164="+919000000003", phone_verified_at=now))
        session.add(Profile(id=off_id, email="off_esc@stab.test", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_id,
                profile_id=off_id,
                department_id=dept_id,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        grievance = Grievance(
            id=uuid4(),
            tracking_no=f"HF-ESC-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            original_text="Road collapse near bridge.",
            status="ASSIGNED",
            current_department_id=dept_id,
            sensitive=False,
        )
        session.add(grievance)
        await session.flush()

        # Blank trigger_key rejected
        blank = await escalate_handler(
            EscalateInput(grievance_id=str(grievance.id), trigger_key="   ", actor_id=str(off_id)),
            actor_type="officer",
            db=session,
        )
        assert blank["success"] is False
        assert blank["error"] == "trigger_key_required"

        # Invalid UUID rejected
        bad_esc = await escalate_handler(
            EscalateInput(grievance_id="not-a-uuid", trigger_key="sla", actor_id=str(off_id)),
            actor_type="officer",
            db=session,
        )
        assert bad_esc["success"] is False
        assert bad_esc["error"] == "invalid_uuid"

        # First escalation creates level 1
        e1 = await escalate_handler(
            EscalateInput(
                grievance_id=str(grievance.id),
                trigger_key="sla_breach",
                actor_id=str(off_id),
                reason="Approaching deadline",
            ),
            actor_type="officer",
            db=session,
        )
        assert e1["success"] is True
        assert e1["escalation_level"] == 1
        assert e1["deduplicated"] is False

        # Repeat with SAME trigger_key is idempotent (no new row, stays level 1)
        e1_dup = await escalate_handler(
            EscalateInput(
                grievance_id=str(grievance.id),
                trigger_key="sla_breach",
                actor_id=str(off_id),
                reason="Retry",
            ),
            actor_type="officer",
            db=session,
        )
        assert e1_dup["success"] is True
        assert e1_dup["deduplicated"] is True
        assert e1_dup["escalation_id"] == e1["escalation_id"]
        assert e1_dup["escalation_level"] == 1

        # New triggers progress to level 2 and level 3
        e2 = await escalate_handler(
            EscalateInput(grievance_id=str(grievance.id), trigger_key="miss_l1", actor_id=str(off_id)),
            actor_type="officer",
            db=session,
        )
        e3 = await escalate_handler(
            EscalateInput(grievance_id=str(grievance.id), trigger_key="miss_l2", actor_id=str(off_id)),
            actor_type="officer",
            db=session,
        )
        assert e2["escalation_level"] == 2
        assert e3["escalation_level"] == 3

        # Further trigger at level 3 does NOT create duplicate row
        e4 = await escalate_handler(
            EscalateInput(grievance_id=str(grievance.id), trigger_key="miss_l3", actor_id=str(off_id)),
            actor_type="officer",
            db=session,
        )
        assert e4["success"] is True
        assert e4["escalation_level"] == 3
        assert e4["max_level_reached"] is True
        assert e4["deduplicated"] is True

        escs = (await session.execute(select(SlaEscalation))).scalars().all()
        assert len(escs) == 3

        audits = (await session.execute(select(AuditLog))).scalars().all()
        assert sum(1 for a in audits if a.action == "escalate_grievance") == 3

        # Simulate IntegrityError race on concurrent insert: returns winner cleanly
        g2 = Grievance(
            id=uuid4(),
            tracking_no=f"HF-RACE-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            original_text="Concurrent escalation test.",
            status="ASSIGNED",
            current_department_id=dept_id,
            sensitive=False,
        )
        session.add(g2)
        await session.flush()

        winner = SlaEscalation(
            id=uuid4(),
            grievance_id=g2.id,
            escalation_level=1,
            reason="Winning concurrent request",
            triggered_by="TOOL",
            idempotency_key=f"tool:{g2.id}:race_trigger",
        )
        calls = {"n": 0}

        async def _fake_find(_session, _key):
            calls["n"] += 1
            return None if calls["n"] == 1 else winner

        with (
            patch("app.tools.escalation._find_by_idempotency_key", side_effect=_fake_find),
            patch(
                "app.tools.escalation.create_sla_escalation",
                side_effect=IntegrityError("dup", {}, Exception("unique violation")),
            ),
        ):
            raced = await escalate_handler(
                EscalateInput(
                    grievance_id=str(g2.id),
                    trigger_key="race_trigger",
                    actor_id=str(off_id),
                ),
                actor_type="officer",
                db=session,
            )
        assert raced["success"] is True
        assert raced["deduplicated"] is True
        assert raced["escalation_id"] == str(winner.id)


def test_langfuse_client_v5_lifecycle_masking_and_fail_safety():
    client = LangfuseClient()
    fake_sdk = MagicMock()
    fake_root = MagicMock()
    fake_root.trace_id = "lf-trace-1"
    fake_child = MagicMock()
    fake_sdk.start_observation.return_value = fake_root
    fake_root.start_observation.return_value = fake_child

    client._enabled = True
    client._client = fake_sdk

    ctx = client.trace(
        trace_id="app-1",
        name="grievance_workflow",
        metadata={"email": "citizen@example.com", "phone": "9876543210"},
    )
    assert ctx["enabled"] is True
    assert ctx["langfuse_trace_id"] == "lf-trace-1"
    passed_meta = fake_sdk.start_observation.call_args.kwargs["metadata"]
    assert passed_meta["email"] == "[EMAIL_REDACTED]"
    assert passed_meta["phone"] == "[PHONE_REDACTED]"

    # Event attaches to active parent root span and masks PII
    client.event(
        trace_id="app-1",
        name="policy_gate",
        payload={"contact": "user@demo.in"},
    )
    fake_root.create_event.assert_called_once()
    event_meta = fake_root.create_event.call_args.kwargs["metadata"]
    assert event_meta["contact"] == "[EMAIL_REDACTED]"

    # Child span attaches to active parent
    span = client.span(
        trace_id="app-1",
        name="intake:node",
        metadata={"contact": "user@demo.in"},
    )
    assert span["enabled"] is True
    child_meta = fake_root.start_observation.call_args.kwargs["metadata"]
    assert child_meta["contact"] == "[EMAIL_REDACTED]"

    client.end_observation(span, output={"status": "completed", "email": "a@b.com"})
    fake_child.end.assert_called_once()
    assert "app-1" in client._root_spans

    # Ending root observation cleans up _root_spans
    client.end_observation(ctx, output={"status": "completed"})
    fake_root.end.assert_called_once()
    assert "app-1" not in client._root_spans

    client.flush()
    fake_sdk.flush.assert_called_once()

    # SDK failure must never raise
    fake_sdk.start_observation.side_effect = RuntimeError("network down")
    assert client.trace(trace_id="app-2", name="fail")["enabled"] is False
    assert client.span(trace_id="app-2", name="fail")["enabled"] is False


@pytest.mark.asyncio
async def test_escalation_authorizes_against_locked_grievance_toctou(isolated_test_environment):
    factory = isolated_test_environment
    dept_a = uuid4()
    dept_b = uuid4()
    cit_id = uuid4()
    off_a = uuid4()
    now = datetime.now(UTC)

    async with factory() as session:
        session.add(Department(id=dept_a, code="DEP_TA", name="Dept TA", is_active=True))
        session.add(Department(id=dept_b, code="DEP_TB", name="Dept TB", is_active=True))
        session.add(Profile(id=cit_id, email="cit_toctou@stab.test", role="citizen", email_verified_at=now))
        session.add(CitizenProfile(id=cit_id, profile_id=cit_id, phone_e164="+919000000004", phone_verified_at=now))
        session.add(Profile(id=off_a, email="off_toctou@stab.test", role="officer", email_verified_at=now))
        session.add(
            OfficerProfile(
                id=off_a,
                profile_id=off_a,
                department_id=dept_a,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        grievance = Grievance(
            id=uuid4(),
            tracking_no=f"HF-TOCTOU-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            original_text="Drainage overflow.",
            status="ASSIGNED",
            current_department_id=dept_a,
            sensitive=False,
        )
        session.add(grievance)
        await session.flush()

        # Simulate concurrent transfer to Dept B and sensitivity flip discovered when locking
        locked_snapshot = Grievance(
            id=grievance.id,
            tracking_no=grievance.tracking_no,
            citizen_id=cit_id,
            original_text=grievance.original_text,
            status="ASSIGNED",
            current_department_id=dept_b,
            sensitive=True,
        )
        captured: dict = {}

        async def _fake_lock(_session, _gid):
            captured["locked_first"] = True
            return locked_snapshot

        from app.policy.authorize import authorize as real_authorize

        async def _spy_authorize(**kwargs):
            captured["locked_before_auth"] = captured.get("locked_first", False)
            captured["passed_grievance"] = kwargs.get("grievance")
            captured["passed_sensitive"] = kwargs.get("grievance_sensitive")
            return await real_authorize(**kwargs)

        with (
            patch("app.tools.escalation._lock_grievance", side_effect=_fake_lock),
            patch("app.tools.escalation.authorize", side_effect=_spy_authorize),
            pytest.raises(PermissionError, match="authorization_denied: grievance_not_accessible"),
        ):
            await escalate_handler(
                EscalateInput(
                    grievance_id=str(grievance.id),
                    trigger_key="toctou_check",
                    actor_id=str(off_a),
                ),
                actor_type="officer",
                db=session,
            )

        assert captured["locked_before_auth"] is True
        assert captured["passed_grievance"] is locked_snapshot
        assert captured["passed_sensitive"] is True
        escs = (await session.execute(select(SlaEscalation))).scalars().all()
        assert len(escs) == 0


@pytest.mark.asyncio
async def test_sensitive_escalation_permissions_and_no_existence_probing(
    isolated_test_environment,
):
    factory = isolated_test_environment
    dept_a = uuid4()
    dept_b = uuid4()
    cit_id = uuid4()
    off_duty_no_perm = uuid4()
    off_duty_with_perm = uuid4()
    off_supervisor = uuid4()
    off_senior = uuid4()
    off_other_dept = uuid4()
    now = datetime.now(UTC)

    async with factory() as session:
        session.add(Department(id=dept_a, code="DEP_SA", name="Dept SA", is_active=True))
        session.add(Department(id=dept_b, code="DEP_SB", name="Dept SB", is_active=True))
        session.add(Profile(id=cit_id, email="cit_s@stab.test", role="citizen", email_verified_at=now))
        session.add(CitizenProfile(id=cit_id, profile_id=cit_id, phone_e164="+919000000005", phone_verified_at=now))

        for oid, email, dept, level, can_sens in (
            (off_duty_no_perm, "duty_no@stab.test", dept_a, "duty", False),
            (off_duty_with_perm, "duty_yes@stab.test", dept_a, "duty", True),
            (off_supervisor, "sup@stab.test", dept_a, "supervisor", False),
            (off_senior, "sen@stab.test", dept_a, "senior", False),
            (off_other_dept, "other_d@stab.test", dept_b, "senior", True),
        ):
            session.add(Profile(id=oid, email=email, role="officer", email_verified_at=now))
            session.add(
                OfficerProfile(
                    id=oid,
                    profile_id=oid,
                    department_id=dept,
                    officer_level=level,
                    can_review_sensitive=can_sens,
                )
            )

        sensitive_g = Grievance(
            id=uuid4(),
            tracking_no=f"HF-SE-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            original_text="Sensitive escalation test.",
            status="IN_REVIEW",
            current_department_id=dept_a,
            sensitive=True,
        )
        session.add(sensitive_g)
        await session.flush()

        logged_messages: list[str] = []

        def _capture_log(msg, *args):
            logged_messages.append(msg % args if args else str(msg))

        with (
            patch("app.policy.authorize.logger.warning", side_effect=_capture_log),
            patch("app.tools.escalation.logger.warning", side_effect=_capture_log),
        ):
            # Duty officer without sensitive permission is denied with normalized message
            with pytest.raises(PermissionError) as exc_sens:
                await escalate_handler(
                    EscalateInput(
                        grievance_id=str(sensitive_g.id),
                        trigger_key="sens_duty_no",
                        actor_id=str(off_duty_no_perm),
                    ),
                    actor_type="officer",
                    db=session,
                )

            # Out-of-department senior officer is denied with the exact same normalized message
            with pytest.raises(PermissionError) as exc_dept:
                await escalate_handler(
                    EscalateInput(
                        grievance_id=str(sensitive_g.id),
                        trigger_key="sens_other_dept",
                        actor_id=str(off_other_dept),
                    ),
                    actor_type="officer",
                    db=session,
                )

            # Nonexistent grievance fails with the exact same normalized message
            with pytest.raises(PermissionError) as exc_missing:
                await escalate_handler(
                    EscalateInput(
                        grievance_id=str(uuid4()),
                        trigger_key="missing_case",
                        actor_id=str(off_duty_no_perm),
                    ),
                    actor_type="officer",
                    db=session,
                )

        assert str(exc_sens.value) == "authorization_denied: grievance_not_accessible"
        assert str(exc_dept.value) == str(exc_sens.value)
        assert str(exc_missing.value) == str(exc_sens.value)
        joined_logs = "\n".join(logged_messages)
        assert "sensitive_review_permission_required" in joined_logs
        assert "outside_officer_department_scope" in joined_logs
        assert "grievance_not_found" in joined_logs

        # Duty officer WITH can_review_sensitive=True is allowed (level 1)
        r1 = await escalate_handler(
            EscalateInput(
                grievance_id=str(sensitive_g.id),
                trigger_key="sens_duty_yes",
                actor_id=str(off_duty_with_perm),
            ),
            actor_type="officer",
            db=session,
        )
        assert r1["success"] is True
        assert r1["escalation_level"] == 1

        # Supervisor without explicit flag is allowed (level 2)
        r2 = await escalate_handler(
            EscalateInput(
                grievance_id=str(sensitive_g.id),
                trigger_key="sens_sup",
                actor_id=str(off_supervisor),
            ),
            actor_type="officer",
            db=session,
        )
        assert r2["success"] is True
        assert r2["escalation_level"] == 2

        # Senior without explicit flag is allowed (level 3)
        r3 = await escalate_handler(
            EscalateInput(
                grievance_id=str(sensitive_g.id),
                trigger_key="sens_sen",
                actor_id=str(off_senior),
            ),
            actor_type="officer",
            db=session,
        )
        assert r3["success"] is True
        assert r3["escalation_level"] == 3
