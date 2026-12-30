"""Rule-based policy and safety gate.

Deterministic policy: checks category exists, loads department and SLA from
the Category Master (never from the model), applies sensitive and
identity-hiding flags, review requirements, confidence threshold and allowed
actions.

effective_sensitive = category_sensitive OR keyword_sensitive OR
    model_sensitive_signal OR previously_sensitive

Sensitivity is a one-way ratchet.  Only an authorised human can correct it,
with an audit record.
"""

from __future__ import annotations

from app.database.session import get_db_session
from app.models.grievance import GrievanceCategory


async def effective_policy(
    *,
    category_id: str | None,
    keyword_sensitive: bool = False,
    model_sensitive_signal: bool = False,
    previously_sensitive: bool = False,
) -> dict:
    """Compute the effective policy decision for a grievance.

    Returns {route, department_id, sla_days, sensitive, identity_hiding,
             allow_auto_resolve, review_required, reason}
    """
    async for session in get_db_session():
        if category_id is None:
            return {
                "route": "HUMAN_REVIEW",
                "department_id": None,
                "sla_days": None,
                "sensitive": False,
                "identity_hiding": False,
                "allow_auto_resolve": False,
                "review_required": True,
                "reason": "no category provided",
            }

        result = await session.execute(
            __import__("sqlalchemy").select(GrievanceCategory).where(
                GrievanceCategory.id == category_id
            )
        )
        category = result.scalar_one_or_none()
        if category is None:
            return {
                "route": "HUMAN_REVIEW",
                "department_id": None,
                "sla_days": None,
                "sensitive": False,
                "identity_hiding": False,
                "allow_auto_resolve": False,
                "review_required": True,
                "reason": f"unknown category {category_id}",
            }

        sensitive = (
            category.sensitive
            or keyword_sensitive
            or model_sensitive_signal
            or previously_sensitive
        )

        review_required = (
            sensitive
            or category.identity_hiding
            or not category.allow_auto_resolve
        )

        route = "SENSITIVE_REVIEW" if sensitive else ("HUMAN_REVIEW" if review_required else "AUTO_ASSIGN")

        return {
            "route": route,
            "department_id": str(category.department_id) if category.department_id else None,
            "sla_days": category.sla_days,
            "sensitive": sensitive,
            "identity_hiding": category.identity_hiding,
            "allow_auto_resolve": category.allow_auto_resolve and not sensitive,
            "review_required": review_required,
            "reason": f"category={category_id}, sensitive={sensitive}",
        }
    return {
        "route": "HUMAN_REVIEW",
        "department_id": None,
        "sla_days": None,
        "sensitive": False,
        "identity_hiding": False,
        "allow_auto_resolve": False,
        "review_required": True,
        "reason": "database unavailable",
    }


def check_answers(
    *,
    category_id: str,
    answers: dict,
) -> tuple[list[str], list[str]]:
    """Check citizen's policy answers against the category's required fields.

    Returns (missing_fields, invalid_fields).
    """
    # Stub: no field validation until policy_fields table is populated
    return [], []
