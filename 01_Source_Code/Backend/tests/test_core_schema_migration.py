"""Tests for HackFusion core SQLAlchemy models and Alembic Migration 0001."""

import contextlib
import importlib.util
import sys
import types
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from app import models
from app.database.session import Base

BACKEND_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_CORE_TABLES = {
    "profiles",
    "citizen_profiles",
    "officer_profiles",
    "departments",
    "grievance_categories",
    "incidents",
    "grievances",
    "grievance_embeddings",
    "historical_grievances",
    "historical_embeddings",
    "intake_sessions",
    "assignments",
    "work_orders",
    "grievance_status_history",
    "notifications",
    "human_reviews",
    "sla_escalations",
    "workflow_jobs",
    "ai_execution_records",
    "audit_logs",
    "llm_cache",
    "llm_usage",
    "phone_verifications",
    "idempotency_keys",
    "app_clock",
}

RESERVED_EXTENSION_TABLES = {
    "policy_versions",
    "local_rules",
    "policy_fields",
    "policy_evaluations",
    "grievance_tasks",
    "task_dependencies",
    "task_transfers",
    "grievance_deadlines",
    "escalation_triggers",
    "repair_evidence",
    "recurrence_findings",
    "reminders",
}


def test_core_tables_registered_with_extension_tables() -> None:
    """Verify all expected core tables are in Base.metadata including extension tables."""
    table_names = {
        t.name for t in Base.metadata.tables.values() if t.schema is None
    }
    assert EXPECTED_CORE_TABLES.issubset(table_names)
    # Extension tables are now registered in metadata
    assert RESERVED_EXTENSION_TABLES.issubset(table_names)
    assert hasattr(models, "Grievance")
    assert hasattr(models, "AppClock")
    assert hasattr(models, "IdempotencyKey")
    assert hasattr(models, "RepairEvidence")
    assert hasattr(models, "RecurrenceFinding")
    assert hasattr(models, "Reminder")
    assert hasattr(models, "PolicyVersion")


def test_foreign_keys_resolve_and_match_types() -> None:
    """Verify all foreign keys resolve cleanly and reference matching column types."""
    for table in Base.metadata.tables.values():
        if table.schema == "auth":
            continue
        for fk in table.foreign_keys:
            target_col = fk.column
            assert target_col is not None
            assert type(fk.parent.type) is type(target_col.type), (
                f"FK type mismatch on {table.name}.{fk.parent.name} -> "
                f"{target_col.table.name}.{target_col.name}"
            )

    profiles_fks = {
        f"{fk.parent.name}->{fk.target_fullname}"
        for fk in Base.metadata.tables["profiles"].foreign_keys
    }
    assert "id->auth.users.id" in profiles_fks


def test_unique_constraints_and_no_redundant_indexes() -> None:
    """Verify required unique constraints exist without duplicate non-unique indexes."""
    citizen_uq = {
        tuple(c.columns.keys())
        for c in Base.metadata.tables["citizen_profiles"].constraints
        if isinstance(c, sa.UniqueConstraint)
    }
    assert ("phone_e164",) in citizen_uq
    assert ("profile_id",) in citizen_uq

    grievance_table = Base.metadata.tables["grievances"]
    grievance_uq = {
        tuple(c.columns.keys())
        for c in grievance_table.constraints
        if isinstance(c, sa.UniqueConstraint)
    }
    assert ("tracking_no",) in grievance_uq
    assert ("idempotency_key",) in grievance_uq

    grievance_idx_cols = {
        tuple(idx.columns.keys()) for idx in grievance_table.indexes
    }
    assert ("tracking_no",) not in grievance_idx_cols
    assert ("idempotency_key",) not in grievance_idx_cols

    idempotency_uq = {
        tuple(c.columns.keys())
        for c in Base.metadata.tables["idempotency_keys"].constraints
        if isinstance(c, sa.UniqueConstraint)
    }
    assert ("scope", "idempotency_key") in idempotency_uq


def test_role_level_status_and_vector_constraints() -> None:
    """Verify CHECK constraints for roles, officer levels, grievance statuses, and 768-d vectors."""
    profile_checks = [
        str(c.sqltext)
        for c in Base.metadata.tables["profiles"].constraints
        if isinstance(c, sa.CheckConstraint)
    ]
    assert any(
        all(role in sql for role in ("'citizen'", "'officer'", "'admin'"))
        for sql in profile_checks
    )

    officer_checks = [
        str(c.sqltext)
        for c in Base.metadata.tables["officer_profiles"].constraints
        if isinstance(c, sa.CheckConstraint)
    ]
    assert any(
        all(lvl in sql for lvl in ("'duty'", "'supervisor'", "'senior'"))
        for sql in officer_checks
    )

    expected_statuses = (
        "'SUBMITTED'",
        "'IN_REVIEW'",
        "'ASSIGNED'",
        "'IN_PROGRESS'",
        "'RESOLVED'",
        "'CLOSED'",
        "'REOPENED'",
    )
    grievance_checks = [
        str(c.sqltext)
        for c in Base.metadata.tables["grievances"].constraints
        if isinstance(c, sa.CheckConstraint)
    ]
    assert any(
        all(st in sql for st in expected_statuses) and "REJECTED" not in sql
        for sql in grievance_checks
    )

    for emb_table_name in ("grievance_embeddings", "historical_embeddings"):
        emb_col = Base.metadata.tables[emb_table_name].columns["embedding"]
        assert isinstance(emb_col.type, Vector)
        assert emb_col.type.dim == 768


def test_required_indexes_exist() -> None:
    """Verify required query and HNSW vector indexes are registered."""
    grievance_indexes = {
        idx.name: tuple(idx.columns.keys())
        for idx in Base.metadata.tables["grievances"].indexes
    }
    assert grievance_indexes["ix_grievances_citizen_id"] == ("citizen_id",)
    assert grievance_indexes["ix_grievances_department_status"] == (
        "current_department_id",
        "status",
    )
    assert grievance_indexes["ix_grievances_category_location_date"] == (
        "category_id",
        "taluka",
        "locality",
        "submitted_at",
    )
    assert grievance_indexes["ix_grievances_sla_due_at"] == ("sla_due_at",)
    assert grievance_indexes["ix_grievances_incident_id"] == ("incident_id",)

    for emb_table_name, idx_name in (
        ("grievance_embeddings", "ix_grievance_embeddings_hnsw"),
        ("historical_embeddings", "ix_historical_embeddings_hnsw"),
    ):
        indexes = {
            idx.name: idx for idx in Base.metadata.tables[emb_table_name].indexes
        }
        assert idx_name in indexes
        assert indexes[idx_name].dialect_options["postgresql"]["using"] == "hnsw"


def test_alembic_env_and_migration_discovery_and_offline_sql(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify Alembic metadata wiring, auth schema exclusion, and 0001 upgrade/downgrade SQL."""
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    env_path = BACKEND_ROOT / "migrations" / "env.py"
    fake_context = types.SimpleNamespace(
        config=cfg,
        is_offline_mode=lambda: True,
        configure=lambda **_kwargs: None,
        begin_transaction=contextlib.nullcontext,
        run_migrations=lambda: None,
    )
    fake_alembic = types.ModuleType("alembic")
    fake_alembic.context = fake_context  # type: ignore[attr-defined]
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "alembic", fake_alembic)
        spec = importlib.util.spec_from_file_location("test_migrations_env_meta", env_path)
        assert spec is not None and spec.loader is not None
        migration_env = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration_env)

    assert migration_env.target_metadata is Base.metadata
    auth_users = Base.metadata.tables["auth.users"]
    assert migration_env.include_object(auth_users, "users", "table", False, None) is False
    assert (
        migration_env.include_object(
            Base.metadata.tables["profiles"], "profiles", "table", False, None
        )
        is True
    )

    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert "0003_phase6_scheduler_jobs" in heads

    command.upgrade(cfg, "head", sql=True)
    upgrade_sql = capsys.readouterr().out
    assert "CREATE EXTENSION IF NOT EXISTS vector" in upgrade_sql
    assert "VECTOR(768)" in upgrade_sql
    assert "REFERENCES auth.users (id) ON DELETE CASCADE" in upgrade_sql
    assert "ck_profiles_role_valid" in upgrade_sql
    assert "ck_grievances_status_valid" in upgrade_sql
    assert "ck_app_clock_singleton_row" in upgrade_sql

    command.downgrade(cfg, "0001_core_schema:base", sql=True)
    downgrade_sql = capsys.readouterr().out
    assert "DROP TABLE app_clock" in downgrade_sql
    assert "DROP TABLE departments" in downgrade_sql
    assert "DROP EXTENSION" not in downgrade_sql
    assert "DROP SCHEMA" not in downgrade_sql

    # Verify PostgreSQL dialect DDL compiles cleanly for all core tables in sorted order.
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        if table.schema == "auth":
            continue
        ddl = str(sa.schema.CreateTable(table).compile(dialect=dialect))
        assert f"CREATE TABLE {table.name}" in ddl
