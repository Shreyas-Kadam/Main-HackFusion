"""Comprehensive Phase 6 tests: SLA scheduler, citizen reminders, escalation, and lifecycle."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.config.settings import get_settings
from app.core.clock import set_demo_clock
from app.models.audit import AuditLog, ScheduledJobRun
from app.models.grievance import (
    EscalationTrigger,
    Grievance,
    GrievanceCategory,
    GrievanceDeadline,
    SlaEscalation,
)
from app.models.notification import Notification
from app.models.recurrence import Reminder
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.services.notification import create_notification
from app.workers.scheduler import BackgroundScheduler
from app.workers.sla_scheduler import (
    PermanentJobError,
    TransientJobError,
    run_citizen_reminders,
    run_sla_scan,
    run_with_retry,
)


async def _seed_phase6_actors(factory) -> tuple[UUID, UUID, UUID]:
    """Seed citizen, officer, and department, returning (citizen_id, officer_id, dept_id)."""
    now = datetime.now(UTC)
    async with factory() as session:
        dept = (
            await session.execute(select(Department).where(Department.code == "D001"))
        ).scalar_one_or_none()
        if dept is None:
            dept = Department(code="D001", name="Public Works")
            session.add(dept)
            await session.flush()

        cat = (
            await session.execute(
                select(GrievanceCategory).where(GrievanceCategory.id == "C001")
            )
        ).scalar_one_or_none()
        if cat is None:
            session.add(
                GrievanceCategory(
                    id="C001",
                    name="Road Repair",
                    department_id=dept.id,
                    sla_days=5,
                    sensitive=False,
                    identity_hiding=False,
                    allow_auto_resolve=True,
                )
            )
            await session.flush()

        cit_id = uuid4()
        off_id = uuid4()
        for uid, email in ((cit_id, f"c-{cit_id.hex[:6]}@demo.in"), (off_id, f"o-{off_id.hex[:6]}@demo.in")):
            await session.execute(
                text("INSERT INTO auth.users (id, email) VALUES (:id, :email) ON CONFLICT (id) DO NOTHING"),
                {"id": uid, "email": email},
            )
        session.add_all(
            [
                Profile(id=cit_id, email=f"c-{cit_id.hex[:6]}@demo.in", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=cit_id,
                    profile_id=cit_id,
                    phone_e164=f"+9198{int(cit_id.hex[:8], 16) % 100000000:08d}",
                    phone_verified_at=now,
                    preferred_language="en",
                ),
                Profile(id=off_id, email=f"o-{off_id.hex[:6]}@demo.in", role="officer", email_verified_at=now),
                OfficerProfile(
                    id=off_id,
                    profile_id=off_id,
                    department_id=dept.id,
                    can_review_sensitive=False,
                    officer_level="duty",
                ),
            ]
        )
        await session.commit()
        return cit_id, off_id, dept.id


@pytest.mark.asyncio
async def test_sla_scan_processes_missed_approaching_and_skips_ineligible(
    isolated_test_environment,
):
    """Eligible missed/approaching SLA records are processed; closed/far-future/no-SLA are skipped."""
    factory = isolated_test_environment
    cit_id, off_id, dept_id = await _seed_phase6_actors(factory)

    fixed_now = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    await set_demo_clock(0, fixed_now, None)

    async with factory() as session:
        g_missed = Grievance(
            id=uuid4(),
            tracking_no=f"HF-MISS-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            current_department_id=dept_id,
            current_officer_id=off_id,
            original_text="Missed SLA pothole",
            status="ASSIGNED",
            sla_due_at=fixed_now - timedelta(hours=3),
            submitted_at=fixed_now - timedelta(days=6),
            idempotency_key=f"m-{uuid4().hex}",
        )
        g_approaching = Grievance(
            id=uuid4(),
            tracking_no=f"HF-APPR-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            current_department_id=dept_id,
            original_text="Approaching SLA streetlight",
            status="IN_PROGRESS",
            sla_due_at=fixed_now + timedelta(hours=6),
            submitted_at=fixed_now - timedelta(days=4),
            idempotency_key=f"a-{uuid4().hex}",
        )
        g_future = Grievance(
            id=uuid4(),
            tracking_no=f"HF-FUT-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            original_text="Plenty of time",
            status="SUBMITTED",
            sla_due_at=fixed_now + timedelta(days=5),
            submitted_at=fixed_now,
            idempotency_key=f"f-{uuid4().hex}",
        )
        g_closed = Grievance(
            id=uuid4(),
            tracking_no=f"HF-CLS-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            original_text="Already closed",
            status="CLOSED",
            sla_due_at=fixed_now - timedelta(days=2),
            submitted_at=fixed_now - timedelta(days=8),
            idempotency_key=f"c-{uuid4().hex}",
        )
        dl = GrievanceDeadline(
            grievance_id=g_missed.id,
            deadline_type="resolution",
            due_at=fixed_now - timedelta(hours=3),
            met=False,
        )
        session.add_all([g_missed, g_approaching, g_future, g_closed, dl])
        await session.commit()

        res = await run_sla_scan(db=session, execution_key="scan-test-1")
        assert res["status"] == "COMPLETED"
        assert res["scanned"] == 3  # g_closed excluded by status filter
        assert res["escalated"] == 1
        assert res["approaching_reminded"] == 1
        assert res["skipped"] == 1
        assert res["failed"] == 0

        esc = (
            await session.execute(select(SlaEscalation).where(SlaEscalation.grievance_id == g_missed.id))
        ).scalars().all()
        assert len(esc) == 1
        assert esc[0].escalation_level == 1

        trig = (
            await session.execute(select(EscalationTrigger).where(EscalationTrigger.grievance_id == g_missed.id))
        ).scalars().all()
        assert len(trig) == 1
        assert trig[0].counted is True

        rems = (
            await session.execute(select(Reminder).where(Reminder.grievance_id == g_approaching.id))
        ).scalars().all()
        assert len(rems) == 1
        assert rems[0].reminder_type == "approaching_sla"

        job_run = (
            await session.execute(select(ScheduledJobRun).where(ScheduledJobRun.execution_key == "scan-test-1"))
        ).scalar_one_or_none()
        assert job_run is not None
        assert job_run.processed_count == 2

        audits = (
            await session.execute(select(AuditLog).where(AuditLog.entity_id == str(g_missed.id)))
        ).scalars().all()
        assert any(a.action == "sla:escalate" for a in audits)

        # Repeated run with a new execution key must NOT duplicate escalations or reminders
        res2 = await run_sla_scan(db=session, execution_key="scan-test-2")
        assert res2["approaching_reminded"] == 0
        # g_missed is now level 1, so level 2 would only trigger if escalated again?
        # Wait: same missed scan advances level 1 -> 2 unless already at max or same key.
        # Verify approaching reminder was NOT duplicated:
        rems_after = (
            await session.execute(select(Reminder).where(Reminder.grievance_id == g_approaching.id))
        ).scalars().all()
        assert len(rems_after) == 1

        # Re-running the SAME execution_key returns cached idempotent job run
        res_dup_key = await run_sla_scan(db=session, execution_key="scan-test-1")
        assert res_dup_key["status"] == "already_executed"


@pytest.mark.asyncio
async def test_citizen_reminders_eligibility_and_idempotency(isolated_test_environment):
    """Silent resolved grievances (>48h) receive 1 reminder; recent/closed/open are skipped."""
    factory = isolated_test_environment
    cit_id, _off_id, _dept_id = await _seed_phase6_actors(factory)

    fixed_now = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    await set_demo_clock(0, fixed_now, None)

    async with factory() as session:
        g_silent = Grievance(
            id=uuid4(),
            tracking_no=f"HF-SIL-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            original_text="Resolved long ago",
            status="RESOLVED",
            resolved_at=fixed_now - timedelta(hours=72),
            submitted_at=fixed_now - timedelta(days=5),
            idempotency_key=f"s-{uuid4().hex}",
        )
        g_recent = Grievance(
            id=uuid4(),
            tracking_no=f"HF-REC-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            original_text="Resolved recently",
            status="RESOLVED",
            resolved_at=fixed_now - timedelta(hours=12),
            submitted_at=fixed_now - timedelta(days=2),
            idempotency_key=f"r-{uuid4().hex}",
        )
        g_closed = Grievance(
            id=uuid4(),
            tracking_no=f"HF-CLO-{uuid4().hex[:6]}",
            citizen_id=cit_id,
            category_id="C001",
            original_text="Closed case",
            status="CLOSED",
            resolved_at=fixed_now - timedelta(hours=96),
            submitted_at=fixed_now - timedelta(days=6),
            idempotency_key=f"cl-{uuid4().hex}",
        )
        session.add_all([g_silent, g_recent, g_closed])
        await session.commit()

        r1 = await run_citizen_reminders(db=session, execution_key="rem-1")
        assert r1["reminded"] == 1
        assert r1["skipped"] == 1  # g_recent skipped; g_closed excluded by query

        notifs = (
            await session.execute(select(Notification).where(Notification.grievance_id == g_silent.id))
        ).scalars().all()
        assert len(notifs) == 1

        # Second run with different execution key must NOT send duplicate reminder
        r2 = await run_citizen_reminders(db=session, execution_key="rem-2")
        assert r2["reminded"] == 0
        rems = (
            await session.execute(select(Reminder).where(Reminder.grievance_id == g_silent.id))
        ).scalars().all()
        assert len(rems) == 1


@pytest.mark.asyncio
async def test_concurrent_execution_prevents_duplicate_reminders_and_escalations(
    isolated_test_environment,
):
    """Concurrent reminder/SLA executions via asyncio.gather do not duplicate side effects."""
    factory = isolated_test_environment
    cit_id, _off_id, _dept_id = await _seed_phase6_actors(factory)
    fixed_now = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    await set_demo_clock(0, fixed_now, None)

    g_id = uuid4()
    async with factory() as session:
        session.add(
            Grievance(
                id=g_id,
                tracking_no=f"HF-CONC-{uuid4().hex[:6]}",
                citizen_id=cit_id,
                category_id="C001",
                original_text="Concurrent reminder target",
                status="RESOLVED",
                resolved_at=fixed_now - timedelta(hours=60),
                submitted_at=fixed_now - timedelta(days=4),
                idempotency_key=f"cc-{uuid4().hex}",
            )
        )
        await session.commit()

    async def _run_rem(idx: int) -> dict:
        async with factory() as s:
            return await run_citizen_reminders(db=s, execution_key=f"conc-rem-{idx}")

    r1, r2 = await asyncio.gather(_run_rem(1), _run_rem(2))
    assert r1["reminded"] + r2["reminded"] == 1

    async with factory() as s:
        rems = (await s.execute(select(Reminder).where(Reminder.grievance_id == g_id))).scalars().all()
        assert len(rems) == 1


@pytest.mark.asyncio
async def test_retry_transient_vs_permanent_failures():
    """Transient errors retry up to max_retries; permanent errors fail immediately."""
    transient_calls = {"count": 0}

    async def _flaky() -> str:
        transient_calls["count"] += 1
        if transient_calls["count"] < 3:
            raise TransientJobError("temporary connection drop")
        return "ok"

    val, attempts = await run_with_retry(_flaky, max_retries=3, backoff_seconds=0.0)
    assert val == "ok"
    assert attempts == 3

    perm_calls = {"count": 0}

    async def _permanent() -> str:
        perm_calls["count"] += 1
        raise PermanentJobError("invalid configuration")

    with pytest.raises(PermanentJobError):
        await run_with_retry(_permanent, max_retries=3, backoff_seconds=0.0)
    assert perm_calls["count"] == 1


@pytest.mark.asyncio
async def test_per_record_failure_isolation_and_no_partial_corruption(
    isolated_test_environment,
):
    """A failed notification for one record does not corrupt its state or block other records."""
    factory = isolated_test_environment
    cit_id, _off_id, _dept_id = await _seed_phase6_actors(factory)
    fixed_now = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    await set_demo_clock(0, fixed_now, None)

    g_bad_id = uuid4()
    g_good_id = uuid4()
    async with factory() as session:
        session.add_all(
            [
                Grievance(
                    id=g_bad_id,
                    tracking_no=f"HF-BAD-{uuid4().hex[:6]}",
                    citizen_id=cit_id,
                    category_id="C001",
                    original_text="Will fail notification",
                    status="RESOLVED",
                    resolved_at=fixed_now - timedelta(hours=60),
                    submitted_at=fixed_now - timedelta(days=4),
                    idempotency_key=f"b-{uuid4().hex}",
                ),
                Grievance(
                    id=g_good_id,
                    tracking_no=f"HF-GOOD-{uuid4().hex[:6]}",
                    citizen_id=cit_id,
                    category_id="C001",
                    original_text="Will succeed notification",
                    status="RESOLVED",
                    resolved_at=fixed_now - timedelta(hours=60),
                    submitted_at=fixed_now - timedelta(days=4),
                    idempotency_key=f"g-{uuid4().hex}",
                ),
            ]
        )
        await session.commit()

        async def _selective_notify(sess, **kwargs):
            if kwargs.get("grievance_id") == g_bad_id:
                raise RuntimeError("notification provider error")
            return await create_notification(sess, **kwargs)

        res = await run_citizen_reminders(
            db=session,
            execution_key="partial-fail-test",
            notify_fn=_selective_notify,
        )
        assert res["status"] == "PARTIAL_FAILURE"
        assert res["reminded"] == 1
        assert res["failed"] == 1

        good_rem = (
            await session.execute(select(Reminder).where(Reminder.grievance_id == g_good_id))
        ).scalars().all()
        assert len(good_rem) == 1

        bad_rem = (
            await session.execute(select(Reminder).where(Reminder.grievance_id == g_bad_id))
        ).scalars().all()
        assert len(bad_rem) == 0


@pytest.mark.asyncio
async def test_scheduler_disabled_and_lifecycle_start_stop(monkeypatch: pytest.MonkeyPatch):
    """Disabled scheduler does not start tasks; enabled scheduler prevents duplicate starts and stops cleanly."""
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    get_settings.cache_clear()
    sched = BackgroundScheduler()
    assert sched.start() is False
    assert sched.is_running is False

    monkeypatch.setenv("SCHEDULER_ENABLED", "true")
    monkeypatch.setenv("SCHEDULER_SLA_SCAN_INTERVAL_SECONDS", "60")
    monkeypatch.setenv("SCHEDULER_REMINDER_INTERVAL_SECONDS", "60")
    get_settings.cache_clear()

    assert sched.start() is True
    assert sched.is_running is True
    assert set(sched.active_jobs) == {"sla_scan", "citizen_reminders"}
    # Duplicate start is a no-op
    assert sched.start() is False

    await sched.stop()
    assert sched.is_running is False
    assert sched.active_jobs == []
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_escalation_respects_cooldown_and_recovers_stale_job_runs(
    isolated_test_environment,
):
    """Repeated SLA scans do not jump levels before escalation_hours; stale RUNNING jobs recover."""
    factory = isolated_test_environment
    cit_id, off_id, dept_id = await _seed_phase6_actors(factory)
    t0 = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
    await set_demo_clock(0, t0, None)

    g_id = uuid4()
    async with factory() as session:
        session.add(
            Grievance(
                id=g_id,
                tracking_no=f"HF-COOL-{uuid4().hex[:6]}",
                citizen_id=cit_id,
                category_id="C001",
                current_department_id=dept_id,
                current_officer_id=off_id,
                original_text="Cooldown escalation test",
                status="ASSIGNED",
                sla_due_at=t0 - timedelta(hours=1),
                submitted_at=t0 - timedelta(days=5),
                idempotency_key=f"cool-{uuid4().hex}",
            )
        )
        # Seed a stale RUNNING job run from an abandoned worker
        session.add(
            ScheduledJobRun(
                job_type="sla_scan",
                execution_key="stale-abandoned-1",
                status="RUNNING",
                started_at=t0 - timedelta(minutes=30),
            )
        )
        await session.commit()

        # First scan -> Level 1 + recovers stale job run
        r1 = await run_sla_scan(db=session, execution_key="cool-scan-1")
        assert r1["escalated"] == 1

        stale_row = (
            await session.execute(
                select(ScheduledJobRun).where(ScheduledJobRun.execution_key == "stale-abandoned-1")
            )
        ).scalar_one()
        assert stale_row.status == "ABANDONED"

        # Immediate second scan (still t0) -> cooldown prevents Level 2 jump
        r2 = await run_sla_scan(db=session, execution_key="cool-scan-2")
        assert r2["escalated"] == 0

        # Ensure level 1 created_at is t0, then advance clock by 25h -> Level 2 triggers
        esc1 = (
            await session.execute(select(SlaEscalation).where(SlaEscalation.grievance_id == g_id))
        ).scalar_one()
        esc1.created_at = t0
        await session.commit()

        await set_demo_clock(0, t0 + timedelta(hours=25), None)
        r3 = await run_sla_scan(db=session, execution_key="cool-scan-3")
        assert r3["escalated"] == 1

        all_escs = (
            await session.execute(select(SlaEscalation).where(SlaEscalation.grievance_id == g_id))
        ).scalars().all()
        assert sorted(e.escalation_level for e in all_escs) == [1, 2]
