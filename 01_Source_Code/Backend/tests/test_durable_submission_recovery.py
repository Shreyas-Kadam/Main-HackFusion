"""Tests for durable, idempotent grievance submission recovery (workflow_state lifecycle)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.models.audit import AuditLog
from app.models.grievance import Grievance
from app.models.notification import Notification
from app.models.user import CitizenProfile, Profile
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance


async def _seed_citizens(factory) -> tuple[UUID, UUID]:
    now = datetime.now(UTC)
    cit1 = uuid4()
    cit2 = uuid4()
    async with factory() as session:
        if hasattr(session, "bind") and session.bind is not None:
            for uid, email in ((cit1, "rec1@test.local"), (cit2, "rec2@test.local")):
                await session.execute(
                    text(
                        "INSERT INTO auth.users (id, email) VALUES (:id, :email) "
                        "ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": uid, "email": email},
                )
        session.add_all(
            [
                Profile(id=cit1, email="rec1@test.local", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=cit1,
                    profile_id=cit1,
                    phone_e164="+919111110001",
                    phone_verified_at=now,
                ),
                Profile(id=cit2, email="rec2@test.local", role="citizen", email_verified_at=now),
                CitizenProfile(
                    id=cit2,
                    profile_id=cit2,
                    phone_e164="+919111110002",
                    phone_verified_at=now,
                ),
            ]
        )
        await session.commit()
    return cit1, cit2


@pytest.mark.asyncio
async def test_workflow_failure_preserves_grievance_and_retry_recovers(isolated_test_environment):
    cit1, _ = await _seed_citizens(isolated_test_environment)
    idem_key = f"recover-wf-{uuid4()}"
    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="Fallen streetlight blocking footpath.",
        original_language="en",
        taluka="Haveli",
        locality="Camp",
    )

    # First attempt fails inside workflow
    async with isolated_test_environment() as session:
        with (
            patch(
                "app.services.grievance.run_grievance_workflow",
                new=AsyncMock(side_effect=RuntimeError("LLM provider timeout")),
            ),
            pytest.raises(RuntimeError, match="LLM provider timeout"),
        ):
            await submit_grievance(session, citizen_id=cit1, payload=payload)

    # Grievance is preserved with ownership intact and workflow_state=FAILED
    async with isolated_test_environment() as check:
        rows = (await check.execute(select(Grievance))).scalars().all()
        assert len(rows) == 1
        assert rows[0].citizen_id == cit1
        assert rows[0].workflow_state == "FAILED"
        assert (await check.execute(select(Notification))).scalars().all() == []

    # Second attempt (retry with same idempotency_key) resumes and completes cleanly
    async with isolated_test_environment() as retry_session:
        recovered = await submit_grievance(retry_session, citizen_id=cit1, payload=payload)
        assert recovered is not None
        assert recovered.citizen_id == cit1
        assert recovered.workflow_state in {"AUTO_ASSIGNED", "HUMAN_REVIEW_PENDING"}

    # Third attempt (already completed) does not duplicate grievance, audit, or notification
    wf_spy = AsyncMock()
    async with isolated_test_environment() as repeat_session:
        with patch("app.services.grievance.run_grievance_workflow", new=wf_spy):
            repeated = await submit_grievance(repeat_session, citizen_id=cit1, payload=payload)
            assert repeated.id == recovered.id
            wf_spy.assert_not_awaited()

    async with isolated_test_environment() as final_check:
        assert len((await final_check.execute(select(Grievance))).scalars().all()) == 1
        notifs = (await final_check.execute(select(Notification))).scalars().all()
        assert len([n for n in notifs if n.event_type == "GRIEVANCE_SUBMITTED"]) == 1
        audits = (await final_check.execute(select(AuditLog))).scalars().all()
        assert len([a for a in audits if a.action == "submit_grievance"]) == 1


@pytest.mark.asyncio
async def test_notification_failure_recovers_without_duplicate_audit(isolated_test_environment):
    cit1, _ = await _seed_citizens(isolated_test_environment)
    idem_key = f"recover-notif-{uuid4()}"
    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="Open manhole near school gate.",
        original_language="en",
    )

    async with isolated_test_environment() as session:
        with (
            patch(
                "app.services.grievance.create_notification",
                new=AsyncMock(side_effect=RuntimeError("notification db error")),
            ),
            pytest.raises(RuntimeError, match="notification db error"),
        ):
            await submit_grievance(session, citizen_id=cit1, payload=payload)

    async with isolated_test_environment() as check:
        rows = (await check.execute(select(Grievance))).scalars().all()
        assert len(rows) == 1
        assert rows[0].workflow_state == "FAILED"
        assert (await check.execute(select(Notification))).scalars().all() == []

    # Retry succeeds and persists exactly one notification and one submit_grievance audit
    async with isolated_test_environment() as retry_session:
        completed = await submit_grievance(retry_session, citizen_id=cit1, payload=payload)
        assert completed.workflow_state in {"AUTO_ASSIGNED", "HUMAN_REVIEW_PENDING"}

    async with isolated_test_environment() as final_check:
        notifs = (await final_check.execute(select(Notification))).scalars().all()
        assert len([n for n in notifs if n.event_type == "GRIEVANCE_SUBMITTED"]) == 1
        audits = (await final_check.execute(select(AuditLog))).scalars().all()
        assert len([a for a in audits if a.action == "submit_grievance"]) == 1


@pytest.mark.asyncio
async def test_processing_state_skips_duplicate_execution_and_blocks_cross_citizen(
    isolated_test_environment,
):
    cit1, cit2 = await _seed_citizens(isolated_test_environment)
    idem_key = f"in-flight-{uuid4()}"
    payload = GrievanceCreate(
        idempotency_key=idem_key,
        category_id="C001",
        original_text="In-flight submission test.",
    )

    async with isolated_test_environment() as session:
        session.add(
            Grievance(
                id=uuid4(),
                tracking_no=f"HF-PROC-{uuid4().hex[:6]}",
                citizen_id=cit1,
                category_id="C001",
                original_text="In-flight submission test.",
                status="SUBMITTED",
                workflow_state="PROCESSING",
                idempotency_key=idem_key,
            )
        )
        await session.commit()

    # Concurrent retry while PROCESSING does not re-run the workflow
    wf_spy = AsyncMock()
    async with isolated_test_environment() as session:
        with patch("app.services.grievance.run_grievance_workflow", new=wf_spy):
            result = await submit_grievance(session, citizen_id=cit1, payload=payload)
            assert result.workflow_state == "PROCESSING"
            wf_spy.assert_not_awaited()

    # Different citizen cannot claim or hijack existing idempotency_key
    async with isolated_test_environment() as session:
        with pytest.raises(PermissionError, match="cross_citizen_access_denied"):
            await submit_grievance(session, citizen_id=cit2, payload=payload)
