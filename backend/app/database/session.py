"""SQLAlchemy async engine, session factory, and declarative Base."""

from collections.abc import AsyncIterator

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config.settings import get_settings

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base for all HackFusion database models."""

    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


# Lightweight reference to Supabase-managed auth.users so FK resolution works
# in SQLAlchemy metadata while Alembic ignores the auth schema.
auth_users_table = sa.Table(
    "users",
    Base.metadata,
    sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
    schema="auth",
    info={"skip_autogenerate": True},
)


def normalize_async_database_url(url: str) -> str:
    """Normalize PostgreSQL connection URLs for SQLAlchemy asyncpg."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return url


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily create and return the async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        database_url = get_settings().database_url
        if not database_url:
            raise RuntimeError("DATABASE_URL is not configured.")
        import os

        pool_class = None
        if os.environ.get("PYTEST_CURRENT_TEST"):
            from sqlalchemy.pool import NullPool

            pool_class = NullPool
        _engine = create_async_engine(
            normalize_async_database_url(database_url),
            pool_pre_ping=True,
            poolclass=pool_class,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Lazily create and return the async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async database session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session
