"""Minimal infrastructure smoke tests for the HackFusion backend scaffold."""

import ast
import contextlib
import importlib
import importlib.util
import sys
import types
from pathlib import Path

import pytest
from alembic.config import Config
from mako.template import Template

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_alembic_config_and_migration_env_valid() -> None:
    """Verify Alembic config, Mako template, and async env.py parse without hardcoded secrets."""
    alembic_ini = BACKEND_ROOT / "alembic.ini"
    assert alembic_ini.is_file()

    cfg = Config(str(alembic_ini))
    assert cfg.get_main_option("script_location") == "migrations"
    assert cfg.get_main_option("prepend_sys_path") == "."
    assert (cfg.get_main_option("sqlalchemy.url") or "") == ""

    mako_path = BACKEND_ROOT / "migrations" / "script.py.mako"
    assert mako_path.is_file()
    Template(filename=str(mako_path))

    env_path = BACKEND_ROOT / "migrations" / "env.py"
    assert env_path.is_file()
    tree = ast.parse(env_path.read_text(encoding="utf-8"), filename=str(env_path))
    defined_functions = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert {
        "get_database_url",
        "run_migrations_offline",
        "run_migrations_online",
        "run_async_migrations",
    }.issubset(defined_functions)


def test_scaffold_packages_and_integrations_importable() -> None:
    """Verify scaffold package namespaces and core integration dependencies are importable."""
    scaffold_packages = [
        "app",
        "app.api",
        "app.api.v1",
        "app.config",
        "app.core",
        "app.database",
        "app.graph",
        "app.policy",
        "app.llm",
        "app.evidence",
        "app.recurrence",
        "app.observability",
        "app.realtime",
        "app.workers",
        "app.services",
        "app.repositories",
        "app.models",
        "app.schemas",
        "app.tools",
        "app.agents",
        "app.agents.rule_based",
        "app.agents.llm_based",
    ]
    for pkg in scaffold_packages:
        module = importlib.import_module(pkg)
        assert module.__name__ == pkg

    integration_modules = [
        "fastapi",
        "pydantic",
        "sqlalchemy",
        "alembic",
        "asyncpg",
        "psycopg",
        "pgvector",
        "langgraph",
        "langfuse",
        "groq",
        "google.genai",
        "socketio",
        "cv2",
        "imagehash",
    ]
    for mod in integration_modules:
        importlib.import_module(mod)


def test_backend_env_example_keys_and_empty_secrets() -> None:
    """Verify backend/.env.example defines expected variables without real secret values."""
    env_example = BACKEND_ROOT / ".env.example"
    assert env_example.is_file()

    entries: dict[str, str] = {}
    for raw_line in env_example.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        assert sep == "="
        entries[key] = value

    required_keys = {
        "APP_ENV",
        "API_PREFIX",
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "DATABASE_URL",
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "DEMO_MODE",
        "LLM_MODE",
    }
    assert required_keys.issubset(entries.keys())

    secret_keys = {
        "SUPABASE_SERVICE_ROLE_KEY",
        "DATABASE_URL",
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "LANGFUSE_SECRET_KEY",
        "PHONE_OTP_API_KEY",
    }
    for key in secret_keys:
        assert entries[key] == ""


def test_migration_env_normalizes_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify migrations/env.py normalizes postgres:// and postgresql:// to asyncpg."""
    env_path = BACKEND_ROOT / "migrations" / "env.py"
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))

    fake_context = types.SimpleNamespace(
        config=alembic_cfg,
        is_offline_mode=lambda: True,
        configure=lambda **_kwargs: None,
        begin_transaction=contextlib.nullcontext,
        run_migrations=lambda: None,
    )
    fake_alembic = types.ModuleType("alembic")
    fake_alembic.context = fake_context  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "alembic", fake_alembic)
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@localhost:5432/db")

    spec = importlib.util.spec_from_file_location("test_migrations_env", env_path)
    assert spec is not None and spec.loader is not None
    env_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(env_mod)

    assert env_mod.get_database_url() == "postgresql+asyncpg://user:pass@localhost:5432/db"

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    assert env_mod.get_database_url() == "postgresql+asyncpg://user:pass@localhost:5432/db"

    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/db")
    assert env_mod.get_database_url() == "postgresql+asyncpg://user:pass@localhost:5432/db"

    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        env_mod.get_database_url()

