"""Pytest configuration for HackFusion backend tests."""

from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import event, text

from app.api.deps import _get_jwk_client, get_db
from app.config.settings import get_settings
from app.main import app as socket_app
from app.models.user import Profile
from tests.in_memory_db import InMemorySessionFactory, InMemoryStore

_DYNAMIC_TABLES = (
    "grievance_status_history",
    "work_orders",
    "assignments",
    "human_reviews",
    "sla_escalations",
    "workflow_jobs",
    "grievance_embeddings",
    "grievance_tasks",
    "task_dependencies",
    "task_transfers",
    "grievance_deadlines",
    "escalation_triggers",
    "repair_evidence",
    "recurrence_findings",
    "reminders",
    "notifications",
    "policy_evaluations",
    "ai_execution_records",
    "audit_logs",
    "scheduled_job_runs",
    "llm_cache",
    "llm_usage",
    "idempotency_keys",
    "phone_verifications",
    "intake_sessions",
    "grievances",
    "incidents",
    "citizen_profiles",
    "officer_profiles",
    "profiles",
)


async def _reset_postgres_dynamic_tables(session_factory) -> None:
    """Truncate transactional tables in real test PostgreSQL between tests."""
    table_list = ", ".join(_DYNAMIC_TABLES)
    async with session_factory() as session:
        await session.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE"))
        await session.commit()


@event.listens_for(Profile, "before_insert")
def _ensure_auth_user(_mapper, connection, profile) -> None:
    """Create the parent auth.users row that Supabase would own (test Postgres only)."""
    if connection.dialect.name != "postgresql" or not os.environ.get("TEST_DATABASE_URL"):
        return
    connection.execute(
        text(
            "INSERT INTO auth.users (id, email) VALUES (:id, :email) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        {"id": profile.id, "email": profile.email},
    )


@pytest.fixture(autouse=True)
def isolated_test_environment(monkeypatch: pytest.MonkeyPatch):
    """Isolate every test from production Supabase and reset state between tests.

    If TEST_DATABASE_URL is set (for example by a CI PostgreSQL service),
    connects only to that isolated test database and truncates transactional
    tables after each test. Otherwise activates an isolated per-test in-memory
    async session factory so tests stay completely offline and deterministic.
    """
    import app.database.session as ds

    ds._engine = None
    ds._session_factory = None
    get_settings.cache_clear()
    _get_jwk_client.cache_clear()

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_JWKS_URL", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")

    test_db_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    inner_app = socket_app.other_asgi_app

    if test_db_url:
        monkeypatch.setenv("DATABASE_URL", test_db_url)
        get_settings.cache_clear()
        factory = ds.get_session_factory()

        async def _override_pg_db():
            async with factory() as session:
                yield session

        inner_app.dependency_overrides[get_db] = _override_pg_db
        try:
            yield factory
        finally:
            inner_app.dependency_overrides.pop(get_db, None)
            try:
                asyncio.run(_reset_postgres_dynamic_tables(factory))
            finally:
                ds._engine = None
                ds._session_factory = None
                get_settings.cache_clear()
    else:
        monkeypatch.setenv("DATABASE_URL", "")
        get_settings.cache_clear()

        store = InMemoryStore()
        store.seed_reference_data()
        factory = InMemorySessionFactory(store)
        ds._session_factory = factory

        async def _override_mem_db():
            async with factory() as session:
                yield session

        inner_app.dependency_overrides[get_db] = _override_mem_db
        try:
            yield factory
        finally:
            inner_app.dependency_overrides.pop(get_db, None)
            ds._engine = None
            ds._session_factory = None
            get_settings.cache_clear()


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
