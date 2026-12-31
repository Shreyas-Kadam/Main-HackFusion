"""Policy rules engine: effective rules, local rule overrides, and answer checks."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import LocalRule, PolicyField, PolicyVersion


async def get_active_policy_version(db: AsyncSession) -> PolicyVersion | None:
    """Return the currently active PolicyVersion, if any."""
    result = await db.execute(
        select(PolicyVersion)
        .where(PolicyVersion.status == "active")
        .order_by(desc(PolicyVersion.activated_at), desc(PolicyVersion.created_at))
        .limit(1)
    )
    return result.scalar_one_or_none()


async def resolve_local_rule(
    *,
    db: AsyncSession,
    category_id: str,
    taluka: str | None = None,
    policy_version_id: UUID | None = None,
) -> tuple[LocalRule | None, PolicyVersion | None]:
    """Load the most specific LocalRule for (category_id, taluka) in the active version."""
    version: PolicyVersion | None = None
    if policy_version_id is not None:
        version = (
            await db.execute(
                select(PolicyVersion).where(PolicyVersion.id == policy_version_id)
            )
        ).scalar_one_or_none()
    else:
        version = await get_active_policy_version(db)

    if version is None:
        return None, None

    rules = (
        await db.execute(
            select(LocalRule).where(
                LocalRule.policy_version_id == version.id,
                LocalRule.category_id == category_id,
            )
        )
    ).scalars().all()

    exact = next((r for r in rules if taluka and r.taluka == taluka), None)
    if exact is not None:
        return exact, version
    fallback = next((r for r in rules if r.taluka is None), None)
    return fallback, version


def apply_local_rule(
    *,
    category_id: str,
    taluka: str | None,
    department_id: str | None,
    sla_days: int | None,
    local_rule: LocalRule | dict[str, Any] | None = None,
) -> tuple[str | None, int | None]:
    """Apply a local rule override for category+taluka.

    Returns (department_id, sla_days) - local rule replaces master values.
    """
    if local_rule is None:
        return department_id, sla_days

    if isinstance(local_rule, dict):
        rule_dept = local_rule.get("department_id")
        rule_sla = local_rule.get("sla_days")
    else:
        rule_dept = str(local_rule.department_id) if local_rule.department_id else None
        rule_sla = local_rule.sla_days

    effective_dept = rule_dept if rule_dept is not None else department_id
    effective_sla = rule_sla if rule_sla is not None else sla_days
    return effective_dept, effective_sla


async def check_policy_answers(
    *,
    db: AsyncSession,
    category_id: str,
    answers: dict[str, Any],
    policy_version_id: UUID | None = None,
) -> tuple[list[str], list[str]]:
    """Validate citizen policy answers against active PolicyField definitions."""
    version_id = policy_version_id
    if version_id is None:
        active = await get_active_policy_version(db)
        if active is None:
            return [], []
        version_id = active.id

    fields = (
        await db.execute(
            select(PolicyField).where(
                PolicyField.policy_version_id == version_id,
                PolicyField.category_id == category_id,
            )
        )
    ).scalars().all()

    missing: list[str] = []
    invalid: list[str] = []
    for fld in fields:
        val = answers.get(fld.field_name)
        is_empty = val is None or (isinstance(val, str) and not val.strip())
        if fld.required and is_empty:
            missing.append(fld.field_name)
            continue
        if is_empty:
            continue
        if fld.field_type == "number":
            try:
                float(val)
            except (TypeError, ValueError):
                invalid.append(fld.field_name)
        elif (
            fld.field_type == "boolean"
            and not isinstance(val, bool)
            and str(val).strip().lower() not in {"true", "false", "1", "0", "yes", "no"}
        ):
            invalid.append(fld.field_name)

    return missing, invalid
