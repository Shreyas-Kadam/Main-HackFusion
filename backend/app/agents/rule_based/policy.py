"""Rule-based policy and safety gate.

Deterministic policy: checks category exists, loads department and SLA from
the Category Master (and active LocalRule overrides), applies sensitive and
identity-hiding flags, prompt-injection flags, review requirements, and
allowed actions.

effective_sensitive = category_sensitive OR keyword_sensitive OR
    model_sensitive_signal OR previously_sensitive
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db_session
from app.models.grievance import GrievanceCategory
from app.policy.rules import (
    apply_local_rule,
    check_policy_answers,
    resolve_local_rule,
)


async def effective_policy(
    *,
    category_id: str | None,
    taluka: str | None = None,
    keyword_sensitive: bool = False,
    model_sensitive_signal: bool = False,
    previously_sensitive: bool = False,
    injection_flagged: bool = False,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Compute the effective policy decision for a grievance using active policy version."""
    base_sensitive = bool(
        keyword_sensitive or model_sensitive_signal or previously_sensitive
    )

    def _fallback_result(reason: str) -> dict[str, Any]:
        return {
            "route": "SENSITIVE_REVIEW" if base_sensitive else "HUMAN_REVIEW",
            "department_id": None,
            "sla_days": None,
            "sensitive": base_sensitive,
            "identity_hiding": False,
            "allow_auto_resolve": False,
            "review_required": True,
            "injection_flagged": bool(injection_flagged),
            "policy_version": None,
            "policy_version_id": None,
            "evidence_mode": "none",
            "escalation_hours": [],
            "reason": reason,
        }

    async def _evaluate(session: AsyncSession) -> dict[str, Any]:
        if category_id is None:
            return _fallback_result("no category provided")

        result = await session.execute(
            select(GrievanceCategory).where(GrievanceCategory.id == category_id)
        )
        category = result.scalar_one_or_none()
        if category is None:
            return _fallback_result(f"unknown category {category_id}")

        local_rule, active_version = await resolve_local_rule(
            db=session,
            category_id=category_id,
            taluka=taluka,
        )

        master_dept = str(category.department_id) if category.department_id else None
        eff_dept, eff_sla = apply_local_rule(
            category_id=category_id,
            taluka=taluka,
            department_id=master_dept,
            sla_days=category.sla_days,
            local_rule=local_rule,
        )

        sensitive = bool(category.sensitive or base_sensitive)
        # Local rule can ADD review, never remove it; prompt-injection ALWAYS requires review
        review_required = bool(
            sensitive
            or category.identity_hiding
            or not category.allow_auto_resolve
            or bool(local_rule and local_rule.review_required)
            or injection_flagged
        )
        allow_auto_resolve = bool(
            category.allow_auto_resolve and not sensitive and not injection_flagged
        )

        route = (
            "SENSITIVE_REVIEW"
            if sensitive
            else ("HUMAN_REVIEW" if review_required else "AUTO_ASSIGN")
        )

        return {
            "route": route,
            "department_id": eff_dept,
            "sla_days": eff_sla,
            "sensitive": sensitive,
            "identity_hiding": category.identity_hiding,
            "allow_auto_resolve": allow_auto_resolve,
            "review_required": review_required,
            "injection_flagged": bool(injection_flagged),
            "policy_version": active_version.version_label if active_version else None,
            "policy_version_id": str(active_version.id) if active_version else None,
            "evidence_mode": local_rule.evidence_mode if local_rule else "none",
            "escalation_hours": list(local_rule.escalation_hours) if local_rule else [],
            "reason": f"category={category_id}, sensitive={sensitive}, injection_flagged={bool(injection_flagged)}",
        }

    if db is not None:
        return await _evaluate(db)

    async for session in get_db_session():
        return await _evaluate(session)
    return _fallback_result("database unavailable")


async def check_answers(
    *,
    category_id: str,
    answers: dict,
    db: AsyncSession | None = None,
) -> tuple[list[str], list[str]]:
    """Check citizen's policy answers against the active version's required fields."""
    if db is not None:
        return await check_policy_answers(db=db, category_id=category_id, answers=answers)

    async for session in get_db_session():
        return await check_policy_answers(db=session, category_id=category_id, answers=answers)
    return [], []
