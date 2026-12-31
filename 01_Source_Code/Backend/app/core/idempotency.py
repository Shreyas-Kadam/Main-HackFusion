"""Idempotency helper for retry-safe state-changing operations.

The same ``(scope, key)`` pair returns the stored result on repeat and never
repeats the action.  Used for grievance submission, work orders, escalations
and any other retry-sensitive command.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import get_db_session
from app.models import IdempotencyKey


async def idempotent[T](
    *,
    scope: str,
    key: str,
    run: Callable[[], T],
) -> T:
    """Execute ``run`` once per ``(scope, key)`` and cache the result.

    On a repeat call with the same scope+key, the stored result is returned
    without executing ``run`` again.

    If the database is unavailable, ``run`` is executed without caching.
    """
    run_started = False
    try:
        async for session in get_db_session():
            result = await session.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.scope == scope,
                    IdempotencyKey.idempotency_key == key,
                )
            )
            row = result.scalar_one_or_none()

            if row is not None and row.status == "COMPLETED" and row.response_payload is not None:
                return row.response_payload  # type: ignore[return-value]

            row_existed = row is not None
            if row is None:
                row = IdempotencyKey(
                    scope=scope,
                    idempotency_key=key,
                    status="IN_PROGRESS",
                )
                session.add(row)
                await session.flush()

            run_started = True
            try:
                if inspect.iscoroutinefunction(run):
                    result_value = await run()
                else:
                    result_value = run()
                row.status = "COMPLETED"
                row.response_payload = (
                    result_value if isinstance(result_value, dict) else {"result": result_value}
                )
                await session.commit()
                return result_value
            except Exception:
                try:
                    await session.rollback()
                    if row_existed:
                        row.status = "FAILED"
                        session.add(row)
                        await session.commit()
                except (SQLAlchemyError, RuntimeError, OSError):
                    pass
                raise
            break
    except (SQLAlchemyError, RuntimeError, OSError):
        if run_started:
            raise
        # Database unavailable before execution — execute without idempotency caching
        if inspect.iscoroutinefunction(run):
            return await run()
        return run()

    # Should be unreachable because the async generator always yields once.
    raise RuntimeError("database session unavailable for idempotency check")


async def get_stored_result(scope: str, key: str) -> dict[str, Any] | None:
    """Return the cached response payload for a completed idempotency key, or None."""
    async for session in get_db_session():
        result = await session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.scope == scope,
                IdempotencyKey.idempotency_key == key,
                IdempotencyKey.status == "COMPLETED",
            )
        )
        row = result.scalar_one_or_none()
        return row.response_payload if row is not None else None
    return None
