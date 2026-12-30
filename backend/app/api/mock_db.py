"""Mock database session for when real DB is unavailable.

Implements the minimal SQLAlchemy AsyncSession interface needed by the
walking skeleton routes. Uses an in-memory store so data created in one
request is available in subsequent requests (within the same process).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any
import uuid as uuid_module


class MockResult:
    """Mock result object that wraps stored rows."""

    def __init__(self, rows: list[Any] | None = None, single: Any | None = None):
        self._rows = rows or []
        self._single = single

    def scalars(self):
        return self

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None

    def one_or_none(self):
        return self._single

    def scalar_one_or_none(self):
        return self._single


class MockSession:
    """Mock async session with in-memory storage."""

    _store: dict[str, list[dict]] = {}

    def __init__(self):
        self._pending_adds: list[Any] = []

    def add(self, instance: Any) -> None:
        """Stage an instance for insertion (committed on flush/commit)."""
        self._pending_adds.append(instance)

    async def flush(self) -> None:
        """Persist staged instances to the in-memory store."""
        for instance in self._pending_adds:
            table_name = instance.__tablename__
            if table_name not in self._store:
                self._store[table_name] = []

            # Assign an ID if not present
            if not hasattr(instance, "id") or instance.id is None:
                instance.id = uuid_module.uuid4()

            # Set timestamps
            now = datetime.now(timezone.utc)
            if hasattr(instance, "created_at") and instance.created_at is None:
                instance.created_at = now
            if hasattr(instance, "updated_at") and instance.updated_at is None:
                instance.updated_at = now

            # Convert instance to dict for storage
            row = {}
            for col in instance.__table__.columns:
                val = getattr(instance, col.name, None)
                if hasattr(val, "isoformat"):
                    val = val.isoformat()
                elif isinstance(val, uuid_module.UUID):
                    val = str(val)
                row[col.name] = val
            self._store[table_name].append(row)

        self._pending_adds.clear()

    async def commit(self) -> None:
        """Commit pending changes (no-op after flush)."""
        pass

    async def refresh(self, instance: Any) -> None:
        """Refresh instance from store (no-op for mock)."""
        pass

    async def close(self) -> None:
        """Close the session (no-op for mock)."""
        pass

    async def execute(self, *args, **kwargs) -> MockResult:
        """Execute a query against the in-memory store.

        Supports basic SQLAlchemy select queries with WHERE clauses on
        primary key equality, and simple table scans.
        """
        from sqlalchemy import select

        # Try to extract the query from args
        if args:
            stmt = args[0]
        else:
            stmt = kwargs.get("statement")

        if stmt is None:
            return MockResult()

        try:
            # Get the table name from the statement's FROM clause
            table_name = None
            if hasattr(stmt, "froms") and stmt.froms:
                for frm in stmt.froms:
                    name = getattr(frm, "name", None) or getattr(frm, "description", None)
                    if name:
                        table_name = name
                        break

            if not table_name or table_name not in self._store:
                return MockResult()

            rows = list(self._store[table_name])

            # Try to extract WHERE conditions for ID-based filtering
            # SQLAlchemy stores where criteria in stmt._where_criteria
            where_criteria = getattr(stmt, "_where_criteria", None)
            if where_criteria:
                filtered = []
                for row in rows:
                    match = True
                    for criterion in where_criteria:
                        # Simple binary expression: column == value
                        if hasattr(criterion, "left") and hasattr(criterion, "right"):
                            col_name = getattr(criterion.left, "name", None)
                            col_value = getattr(criterion.right, "value", None)
                            if col_name is not None and col_value is not None:
                                stored_val = row.get(col_name)
                                # Normalize UUIDs to strings for comparison
                                if isinstance(col_value, uuid_module.UUID):
                                    col_value = str(col_value)
                                if isinstance(stored_val, uuid_module.UUID):
                                    stored_val = str(stored_val)
                                if stored_val != col_value:
                                    match = False
                                    break
                        elif hasattr(criterion, "comparator"):
                            pass
                    if match:
                        filtered.append(row)
                rows = filtered

            return MockResult(rows=rows)

        except Exception:
            return MockResult()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


async def get_mock_db() -> AsyncIterator[MockSession]:
    """Yield a mock database session."""
    yield MockSession()
