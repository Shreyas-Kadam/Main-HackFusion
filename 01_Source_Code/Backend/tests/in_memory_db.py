"""Isolated in-memory async SQLAlchemy test session for offline backend tests.

Used automatically by pytest when TEST_DATABASE_URL is not configured,
preventing tests from ever reading or connecting to production Supabase.
Stores actual ORM model instances per test so business logic, defaults,
Pydantic validation, and role/auth checks behave consistently.
"""

from __future__ import annotations

import threading
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BooleanClauseList,
    False_,
    Grouping,
    Null,
    TextClause,
    True_,
    UnaryExpression,
)
from sqlalchemy.sql.functions import Function
from sqlalchemy.sql.selectable import Select


class InMemoryResult:
    """Minimal SQLAlchemy Result / ScalarResult wrapper for in-memory queries."""

    def __init__(self, rows: list[Any] | None = None, single: Any | None = None) -> None:
        self._rows = list(rows or [])
        self._single = single
        self._is_scalar = False

    def scalars(self) -> InMemoryResult:
        self._is_scalar = True
        return self

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def one_or_none(self) -> Any | None:
        if len(self._rows) > 1:
            raise RuntimeError("Multiple rows found when expecting at most one.")
        return self._rows[0] if self._rows else self._single

    def scalar_one_or_none(self) -> Any | None:
        return self.one_or_none()

    def scalar(self) -> Any | None:
        return self.first() if self._single is None else self._single

    def scalar_one(self) -> Any:
        row = self.one_or_none()
        if row is None:
            raise RuntimeError("No row found when expecting one.")
        return row

    def __iter__(self):
        return iter(self._rows)


def _apply_column_defaults(instance: Any, now: datetime) -> None:
    """Populate missing Python/server defaults on an ORM model instance."""
    table = instance.__table__
    for col in table.columns:
        current = getattr(instance, col.name, None)
        if current is not None:
            continue

        if col.default is not None:
            if col.default.is_scalar:
                setattr(instance, col.name, col.default.arg)
                continue
            if col.default.is_callable:
                fn = col.default.arg
                try:
                    value = fn(None)
                except TypeError:
                    value = fn()
                setattr(instance, col.name, value)
                continue

        if col.server_default is not None:
            arg = col.server_default.arg
            if isinstance(arg, False_):
                setattr(instance, col.name, False)
            elif isinstance(arg, True_):
                setattr(instance, col.name, True)
            elif isinstance(arg, Function) or "now" in str(arg).lower():
                setattr(instance, col.name, now)
            elif isinstance(arg, (TextClause, str)):
                text_val = str(arg).strip()
                if text_val == "'{}'::jsonb":
                    setattr(instance, col.name, {})
                elif text_val == "'[]'::jsonb":
                    setattr(instance, col.name, [])
                elif text_val.startswith("'") and text_val.endswith("'"):
                    setattr(instance, col.name, text_val[1:-1])
                elif text_val.isdigit():
                    setattr(instance, col.name, int(text_val))
            continue

        # Fallback for primary-key UUIDs and common timestamps without explicit ColumnDefault
        if col.primary_key and isinstance(col.type, postgresql.UUID):
            setattr(instance, col.name, uuid.uuid4())
        elif col.name in ("created_at", "updated_at", "submitted_at") and isinstance(
            col.type, sa.DateTime
        ):
            setattr(instance, col.name, now)


def _pk_tuple(instance: Any) -> tuple[Any, ...]:
    table = instance.__table__
    return tuple(getattr(instance, col.name) for col in table.primary_key.columns)


def _extract_col_name(expr: Any) -> str | None:
    if hasattr(expr, "name") and not isinstance(expr, TextClause):
        return expr.name
    return None


def _extract_literal(expr: Any) -> Any:
    if isinstance(expr, Null):
        return None
    if isinstance(expr, False_):
        return False
    if isinstance(expr, True_):
        return True
    if hasattr(expr, "effective_value"):
        return expr.effective_value
    if hasattr(expr, "value"):
        return expr.value
    return expr


def _matches_clause(row: Any, clause: Any) -> bool:
    if isinstance(clause, Grouping):
        return _matches_clause(row, clause.element)

    if isinstance(clause, BooleanClauseList):
        if clause.operator is operators.and_:
            return all(_matches_clause(row, sub) for sub in clause.clauses)
        if clause.operator is operators.or_:
            return any(_matches_clause(row, sub) for sub in clause.clauses)

    if isinstance(clause, UnaryExpression) and clause.operator is operators.not_:
        return not _matches_clause(row, clause.element)

    if isinstance(clause, BinaryExpression):
        left_col = _extract_col_name(clause.left)
        right_col = _extract_col_name(clause.right)
        left_val = getattr(row, left_col, None) if left_col else _extract_literal(clause.left)
        right_val = getattr(row, right_col, None) if right_col else _extract_literal(clause.right)

        op = clause.operator
        if op is operators.eq:
            return left_val == right_val
        if op is operators.ne:
            return left_val != right_val
        if op is operators.is_:
            return left_val is right_val
        if op is operators.is_not:
            return left_val is not right_val
        if op is operators.in_op:
            return left_val in (right_val or ())
        if op is operators.not_in_op:
            return left_val not in (right_val or ())
        if left_val is None or right_val is None:
            return False
        if op is operators.lt:
            return left_val < right_val
        if op is operators.le:
            return left_val <= right_val
        if op is operators.gt:
            return left_val > right_val
        if op is operators.ge:
            return left_val >= right_val
        if op is operators.ilike_op:
            pattern = str(right_val).replace("%", "").lower()
            return pattern in str(left_val).lower()
        if op is operators.like_op:
            pattern = str(right_val).replace("%", "")
            return pattern in str(left_val)

    return True


def _sort_rows(rows: list[Any], order_clauses: tuple[Any, ...]) -> list[Any]:
    result = list(rows)
    for clause in reversed(order_clauses):
        is_desc = False
        target = clause
        if isinstance(clause, UnaryExpression) and clause.modifier is operators.desc_op:
            is_desc = True
            target = clause.element
        elif isinstance(clause, UnaryExpression) and clause.modifier is operators.asc_op:
            target = clause.element

        col_name = _extract_col_name(target)
        if not col_name:
            continue

        result.sort(
            key=lambda row, name=col_name: (
                getattr(row, name, None) is None,
                "" if getattr(row, name, None) is None else getattr(row, name),
            ),
            reverse=is_desc,
        )
    return result


class InMemoryStore:
    """Thread-safe in-memory storage keyed by table name and primary key."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.tables: dict[str, dict[tuple[Any, ...], Any]] = {}

    def upsert(self, instance: Any) -> None:
        with self.lock:
            now = datetime.now(UTC)
            _apply_column_defaults(instance, now)
            table_name = instance.__tablename__
            bucket = self.tables.setdefault(table_name, {})
            bucket[_pk_tuple(instance)] = instance

    def remove(self, instance: Any) -> None:
        with self.lock:
            bucket = self.tables.get(instance.__tablename__)
            if bucket is not None:
                bucket.pop(_pk_tuple(instance), None)

    def seed_reference_data(self) -> None:
        """Populate baseline departments, grievance categories, and AppClock."""
        from app.models.audit import AppClock
        from app.models.grievance import GrievanceCategory
        from app.models.user import Department
        from scripts.seed_categories import CATEGORIES, DEPARTMENTS

        dept_map: dict[str, uuid.UUID] = {}
        for dept_def in DEPARTMENTS:
            dept_id = uuid.uuid4()
            dept_map[dept_def["code"]] = dept_id
            self.upsert(
                Department(
                    id=dept_id,
                    code=dept_def["code"],
                    name=dept_def["name"],
                    jurisdiction=dept_def["jurisdiction"],
                )
            )

        for cat in CATEGORIES:
            (
                cat_id,
                name,
                dept_code,
                sla_days,
                sensitive,
                identity_hiding,
                auto_resolve,
                priority,
            ) = cat
            self.upsert(
                GrievanceCategory(
                    id=cat_id,
                    name=name,
                    department_id=dept_map.get(dept_code),
                    sla_days=sla_days,
                    sensitive=sensitive,
                    identity_hiding=identity_hiding,
                    allow_auto_resolve=auto_resolve,
                    priority_default=priority,
                )
            )

        self.upsert(AppClock(id=1, offset_seconds=0, fixed_now=None))


class InMemoryAsyncSession:
    """AsyncSession-compatible test double backed by an InMemoryStore."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store
        self._pending_adds: list[Any] = []
        self._pending_deletes: list[Any] = []

    def add(self, instance: Any) -> None:
        self._pending_adds.append(instance)

    def add_all(self, instances: list[Any]) -> None:
        self._pending_adds.extend(instances)

    async def delete(self, instance: Any) -> None:
        self._pending_deletes.append(instance)

    async def flush(self) -> None:
        with self._store.lock:
            for instance in self._pending_adds:
                self._store.upsert(instance)
            for instance in self._pending_deletes:
                self._store.remove(instance)
            self._pending_adds.clear()
            self._pending_deletes.clear()

    async def commit(self) -> None:
        await self.flush()

    async def rollback(self) -> None:
        self._pending_adds.clear()
        self._pending_deletes.clear()

    async def refresh(self, instance: Any) -> None:
        return None

    async def close(self) -> None:
        self._pending_adds.clear()
        self._pending_deletes.clear()

    async def get(self, entity: type[Any], ident: Any) -> Any | None:
        await self.flush()
        with self._store.lock:
            bucket = self._store.tables.get(entity.__tablename__, {})
            key = ident if isinstance(ident, tuple) else (ident,)
            return bucket.get(key)

    async def execute(self, statement: Any, _params: Any = None) -> InMemoryResult:
        await self.flush()

        if isinstance(statement, TextClause):
            if statement.text.strip().upper() == "SELECT 1":
                return InMemoryResult([(1,)], single=1)
            return InMemoryResult([])

        if not isinstance(statement, Select):
            return InMemoryResult([])

        descs = statement.column_descriptions
        if not descs:
            return InMemoryResult([])

        entity = descs[0].get("entity")
        expr = descs[0].get("expr")
        table = getattr(entity, "__table__", None)
        if table is None and hasattr(expr, "table"):
            table = expr.table

        if table is None:
            # Handle aggregate COUNT queries when no direct entity table is bound
            return InMemoryResult([0], single=0)

        with self._store.lock:
            rows = list(self._store.tables.get(table.name, {}).values())

        for criterion in getattr(statement, "_where_criteria", ()):
            rows = [r for r in rows if _matches_clause(r, criterion)]

        if isinstance(expr, Function) and expr.name.lower() == "count":
            count_val = len(rows)
            return InMemoryResult([count_val], single=count_val)

        order_clauses = getattr(statement, "_order_by_clauses", ())
        if order_clauses:
            rows = _sort_rows(rows, order_clauses)

        offset_clause = getattr(statement, "_offset_clause", None)
        if offset_clause is not None:
            offset_val = _extract_literal(offset_clause)
            if isinstance(offset_val, int) and offset_val > 0:
                rows = rows[offset_val:]

        limit_clause = getattr(statement, "_limit_clause", None)
        if limit_clause is not None:
            limit_val = _extract_literal(limit_clause)
            if isinstance(limit_val, int) and limit_val >= 0:
                rows = rows[:limit_val]

        return InMemoryResult(rows)

    async def scalar(self, statement: Any, params: Any = None) -> Any | None:
        result = await self.execute(statement, params)
        return result.scalar_one_or_none()

    async def scalars(self, statement: Any, params: Any = None) -> InMemoryResult:
        return (await self.execute(statement, params)).scalars()


class InMemorySessionFactory:
    """Callable async_sessionmaker replacement yielding InMemoryAsyncSession."""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    @asynccontextmanager
    async def __call__(self):
        session = InMemoryAsyncSession(self.store)
        try:
            yield session
        finally:
            await session.close()
