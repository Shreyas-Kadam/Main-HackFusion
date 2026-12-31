"""Regression tests for idempotent() safety and JSON-serializable grievance creation."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.idempotency import idempotent
from app.database.session import get_db_session
from app.models import IdempotencyKey
from app.schemas.grievance import GrievanceCreate
from app.services.grievance import submit_grievance
from tests.seed_helpers import seed_citizen


async def test_submit_grievance_stores_json_serializable_idempotency_payload():
    """grievance:create idempotency payload must be JSON-serializable and COMPLETED."""
    key = "reg-idem-grievance-001"
    citizen_id = UUID("00000000-0000-0000-0000-000000000001")
    payload = GrievanceCreate(
        idempotency_key=key,
        category_id="C001",
        original_text="Water logging on Main Street near the bus stop.",
        original_language="en",
        taluka="Nanded",
        locality="Main Street",
    )

    async for session in get_db_session():
        await seed_citizen(session, citizen_id)

        grievance = await submit_grievance(
            session,
            citizen_id=citizen_id,
            payload=payload,
            run_graph=False,
        )
        assert grievance is not None
        result = await session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.scope == "grievance:create",
                IdempotencyKey.idempotency_key == key,
            )
        )
        row = result.scalar_one_or_none()
        assert row is not None
        assert row.status == "COMPLETED"
        assert isinstance(row.response_payload, dict)
        # Must be strictly JSON-serializable (no raw ORM instances).
        encoded = json.dumps(row.response_payload)
        decoded = json.loads(encoded)
        assert decoded["tracking_no"] == grievance.tracking_no
        assert decoded["id"] == str(grievance.id)
        break


async def test_idempotent_does_not_rerun_if_commit_fails_after_run_started():
    """If persisting the idempotency record fails after run() executes, do not rerun run()."""
    calls = 0

    async def _side_effect() -> dict:
        nonlocal calls
        calls += 1
        return {"ok": True}

    fake_result = AsyncMock()
    fake_result.scalar_one_or_none = lambda: None

    fake_session = AsyncMock()
    fake_session.execute = AsyncMock(return_value=fake_result)
    fake_session.add = lambda obj: None
    fake_session.flush = AsyncMock()
    fake_session.commit = AsyncMock(side_effect=SQLAlchemyError("commit boom"))
    fake_session.rollback = AsyncMock()

    async def _fake_get_db_session():
        yield fake_session

    with (
        patch("app.core.idempotency.get_db_session", _fake_get_db_session),
        pytest.raises(SQLAlchemyError, match="commit boom"),
    ):
        await idempotent(
            scope="test:no-rerun",
            key="k-1",
            run=_side_effect,
        )

    assert calls == 1
