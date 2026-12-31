"""Genuine PostgreSQL multi-session concurrency tests.

TEST-ONLY module: skipped explicitly when TEST_DATABASE_URL is unset (offline
local runs) and executed automatically in GitHub Actions CI against
pgvector/pgvector:pg16. Never touches production Supabase.
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.models import IdempotencyKey
from app.models.audit import AuditLog
from app.models.grievance import Grievance, SlaEscalation
from app.models.notification import Notification
from app.models.user import CitizenProfile, Department, OfficerProfile, Profile
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance
from app.tools.escalation import EscalateInput, escalate_handler

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not os.environ.get("TEST_DATABASE_URL", "").strip(),
        reason="Requires isolated TEST_DATABASE_URL (PostgreSQL CI); skipped offline.",
    ),
]


async def _seed_citizen_and_dept(factory) -> tuple[UUID, UUID, UUID]:
    now = datetime.now(UTC)
    dept_id = uuid4()
    cit_id = uuid4()
    off_id = uuid4()

    async with factory() as session:
        for uid, email in (
            (cit_id, f"pg-cit-{cit_id.hex[:6]}@test.local"),
            (off_id, f"pg-off-{off_id.hex[:6]}@test.local"),
        ):
            await session.execute(
                text(
                    "INSERT INTO auth.users (id, email) VALUES (:id, :email) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": uid, "email": email},
            )
        session.add(
            Department(
                id=dept_id,
                code=f"PG_{dept_id.hex[:6].upper()}",
                name="PG Concurrency Dept",
                is_active=True,
            )
        )
        session.add(
            Profile(
                id=cit_id,
                email=f"pg-cit-{cit_id.hex[:6]}@test.local",
                role="citizen",
                email_verified_at=now,
            )
        )
        session.add(
            CitizenProfile(
                id=cit_id,
                profile_id=cit_id,
                phone_e164=f"+9192{int(cit_id.hex[:8], 16) % 100000000:08d}",
                phone_verified_at=now,
            )
        )
        session.add(
            Profile(
                id=off_id,
                email=f"pg-off-{off_id.hex[:6]}@test.local",
                role="officer",
                email_verified_at=now,
            )
        )
        session.add(
            OfficerProfile(
                id=off_id,
                profile_id=off_id,
                department_id=dept_id,
                officer_level="duty",
                can_review_sensitive=False,
            )
        )
        await session.commit()
    return cit_id, off_id, dept_id


def _fake_workflow_output(dept_id: UUID) -> dict:
    return {
        "policy_route": "AUTO_ASSIGN",
        "department_id": str(dept_id),
        "sensitive": False,
        "identity_hiding": False,
        "injection_flagged": False,
        "priority_result": {"priority": "MEDIUM", "priority_score": 50},
        "sla_result": {"sla_days": 5},
        "action_results": [],
    }


async def test_pg_concurrent_same_key_submissions(isolated_test_environment):
    """A: Two independent sessions submitting the same idempotency_key concurrently.

    Verifies concurrent same-key handling and idempotency-key serialization
    (not simultaneous INSERT INTO grievances contention, because the
    IdempotencyKey unique index serializes requests earlier).
    """
    factory = isolated_test_environment
    cit_id, _, dept_id = await _seed_citizen_and_dept(factory)
    idem_key = f"pg-same-key-{uuid4()}"
    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="Concurrent submission with identical key.",
        original_language="en",
    )

    wf_calls = 0

    async def _controlled_workflow(_state: dict) -> dict:
        nonlocal wf_calls
        wf_calls += 1
        return _fake_workflow_output(dept_id)

    async def _submit_once():
        async with factory() as session:
            return await submit_grievance(session, citizen_id=cit_id, payload=payload)

    entry_barrier = asyncio.Barrier(2)

    async def _submit_synchronized():
        await asyncio.wait_for(entry_barrier.wait(), timeout=10.0)
        return await _submit_once()

    with patch("app.services.grievance.run_grievance_workflow", side_effect=_controlled_workflow):
        t1 = asyncio.create_task(_submit_synchronized())
        t2 = asyncio.create_task(_submit_synchronized())
        try:
            r1, r2 = await asyncio.wait_for(asyncio.gather(t1, t2), timeout=15.0)
        finally:
            for t in (t1, t2):
                if not t.done():
                    t.cancel()
            await asyncio.gather(t1, t2, return_exceptions=True)

    assert wf_calls == 1
    assert r1 is not None and r2 is not None
    assert r1.id == r2.id
    assert r1.tracking_no == r2.tracking_no
    assert r1.citizen_id == cit_id

    async with factory() as check:
        rows = (
            await check.execute(select(Grievance).where(Grievance.idempotency_key == idem_key))
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].workflow_state == "AUTO_ASSIGNED"
        audits = (
            await check.execute(
                select(AuditLog).where(
                    AuditLog.action == "submit_grievance",
                    AuditLog.entity_id == str(rows[0].id),
                )
            )
        ).scalars().all()
        assert len(audits) == 1
        notifs = (
            await check.execute(
                select(Notification).where(
                    Notification.grievance_id == rows[0].id,
                    Notification.event_type == "GRIEVANCE_SUBMITTED",
                )
            )
        ).scalars().all()
        assert len(notifs) == 1


async def test_pg_concurrent_failed_recovery(isolated_test_environment):
    """B: Two concurrent retries contending on SELECT ... FOR UPDATE for a FAILED row."""
    from app.services.grievance import (
        _get_grievance_by_key_for_update as real_get_for_update,
    )

    factory = isolated_test_environment
    cit_id, _, dept_id = await _seed_citizen_and_dept(factory)
    idem_key = f"pg-failed-retry-{uuid4()}"
    gid = uuid4()

    async with factory() as session:
        session.add(
            Grievance(
                id=gid,
                tracking_no=f"HF-FAIL-{uuid4().hex[:6]}",
                citizen_id=cit_id,
                category_id="C001",
                original_text="Retry after failed workflow.",
                status="SUBMITTED",
                workflow_state="FAILED",
                idempotency_key=idem_key,
            )
        )
        await session.commit()

    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="Retry after failed workflow.",
        original_language="en",
    )

    wf_calls = 0
    lock_attempts = 0
    observed_failed = 0
    lock_barrier = asyncio.Barrier(2)

    async def _synced_get_for_update(session, key):
        nonlocal lock_attempts, observed_failed
        lock_attempts += 1
        # Release both sessions simultaneously into the initial SELECT ... FOR UPDATE lookup.
        if lock_attempts <= 2:
            await asyncio.wait_for(lock_barrier.wait(), timeout=10.0)
        row = await real_get_for_update(session, key)
        if row is not None and row.workflow_state == "FAILED":
            observed_failed += 1
        return row

    async def _controlled_workflow(_state: dict) -> dict:
        nonlocal wf_calls
        wf_calls += 1
        return _fake_workflow_output(dept_id)

    async def _retry_once():
        async with factory() as session:
            return await submit_grievance(session, citizen_id=cit_id, payload=payload)

    with (
        patch(
            "app.services.grievance._get_grievance_by_key_for_update",
            side_effect=_synced_get_for_update,
        ),
        patch("app.services.grievance.run_grievance_workflow", side_effect=_controlled_workflow),
    ):
        t1 = asyncio.create_task(_retry_once())
        t2 = asyncio.create_task(_retry_once())
        try:
            await asyncio.wait_for(asyncio.gather(t1, t2), timeout=15.0)
        finally:
            for t in (t1, t2):
                if not t.done():
                    t.cancel()
            await asyncio.gather(t1, t2, return_exceptions=True)

    assert lock_attempts >= 2
    assert observed_failed >= 1
    assert wf_calls == 1
    async with factory() as check:
        row = (await check.execute(select(Grievance).where(Grievance.id == gid))).scalar_one()
        assert row.workflow_state == "AUTO_ASSIGNED"
        audits = (
            await check.execute(
                select(AuditLog).where(
                    AuditLog.action == "submit_grievance",
                    AuditLog.entity_id == str(gid),
                )
            )
        ).scalars().all()
        assert len(audits) == 1
        notifs = (
            await check.execute(
                select(Notification).where(
                    Notification.grievance_id == gid,
                    Notification.event_type == "GRIEVANCE_SUBMITTED",
                )
            )
        ).scalars().all()
        assert len(notifs) == 1


async def test_pg_concurrent_processing_retry_not_cached(isolated_test_environment):
    """C: Second request while first is PROCESSING skips workflow and does not cache COMPLETED."""
    factory = isolated_test_environment
    cit_id, _, dept_id = await _seed_citizen_and_dept(factory)
    idem_key = f"pg-proc-retry-{uuid4()}"
    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="Hold workflow in PROCESSING state.",
        original_language="en",
    )

    wf_calls = 0
    wf_entered = asyncio.Event()
    release_wf = asyncio.Event()

    async def _held_workflow(_state: dict) -> dict:
        nonlocal wf_calls
        wf_calls += 1
        wf_entered.set()
        await asyncio.wait_for(release_wf.wait(), timeout=10.0)
        return _fake_workflow_output(dept_id)

    async def _submit_once():
        async with factory() as session:
            return await submit_grievance(session, citizen_id=cit_id, payload=payload)

    with patch("app.services.grievance.run_grievance_workflow", side_effect=_held_workflow):
        t1 = asyncio.create_task(_submit_once())
        try:
            await asyncio.wait_for(wf_entered.wait(), timeout=10.0)

            # Second request executes while t1 is holding workflow_state=PROCESSING
            r2 = await asyncio.wait_for(_submit_once(), timeout=10.0)
            assert r2.workflow_state == "PROCESSING"
            assert wf_calls == 1

            # Verify IdempotencyKey was NOT prematurely cached as COMPLETED for r2
            async with factory() as mid_check:
                idem_row = (
                    await mid_check.execute(
                        select(IdempotencyKey).where(
                            IdempotencyKey.scope == "grievance:create",
                            IdempotencyKey.idempotency_key == idem_key,
                        )
                    )
                ).scalar_one_or_none()
                assert idem_row is None or idem_row.status != "COMPLETED"

            release_wf.set()
            r1 = await asyncio.wait_for(t1, timeout=15.0)
            assert r1.workflow_state == "AUTO_ASSIGNED"
            assert wf_calls == 1
        finally:
            release_wf.set()
            if not t1.done():
                t1.cancel()
            await asyncio.gather(t1, return_exceptions=True)

    async with factory() as final_check:
        audits = (
            await final_check.execute(
                select(AuditLog).where(
                    AuditLog.action == "submit_grievance",
                    AuditLog.entity_id == str(r1.id),
                )
            )
        ).scalars().all()
        assert len(audits) == 1
        notifs = (
            await final_check.execute(
                select(Notification).where(
                    Notification.grievance_id == r1.id,
                    Notification.event_type == "GRIEVANCE_SUBMITTED",
                )
            )
        ).scalars().all()
        assert len(notifs) == 1


async def test_pg_concurrent_escalation_same_trigger(isolated_test_environment):
    """D: Two independent PostgreSQL sessions escalating the same trigger concurrently."""
    factory = isolated_test_environment
    cit_id, off_id, dept_id = await _seed_citizen_and_dept(factory)
    gid = uuid4()

    async with factory() as session:
        session.add(
            Grievance(
                id=gid,
                tracking_no=f"HF-ESC-{uuid4().hex[:6]}",
                citizen_id=cit_id,
                category_id="C001",
                original_text="Concurrent escalation test.",
                status="ASSIGNED",
                current_department_id=dept_id,
                sensitive=False,
            )
        )
        await session.commit()

    barrier = asyncio.Barrier(2)

    async def _escalate_once():
        async with factory() as session:
            await asyncio.wait_for(barrier.wait(), timeout=10.0)
            res = await escalate_handler(
                EscalateInput(
                    grievance_id=str(gid),
                    trigger_key="pg_race_trigger",
                    actor_id=str(off_id),
                    reason="Concurrent SLA breach",
                ),
                actor_type="officer",
                db=session,
            )
            await session.commit()
            return res

    r1, r2 = await asyncio.wait_for(
        asyncio.gather(_escalate_once(), _escalate_once()),
        timeout=15.0,
    )

    assert r1["success"] is True and r2["success"] is True
    assert r1["escalation_id"] == r2["escalation_id"]
    assert {r1["deduplicated"], r2["deduplicated"]} == {False, True}

    async with factory() as check:
        escs = (
            await check.execute(
                select(SlaEscalation).where(SlaEscalation.grievance_id == gid)
            )
        ).scalars().all()
        assert len(escs) == 1
        assert escs[0].escalation_level == 1

        audits = (
            await check.execute(
                select(AuditLog).where(
                    AuditLog.action == "escalate_grievance",
                    AuditLog.entity_id == str(gid),
                )
            )
        ).scalars().all()
        assert len(audits) == 1
