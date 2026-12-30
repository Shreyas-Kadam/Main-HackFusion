"""Policy validator: reject bad updates, duplicate IDs, unknown refs, and unsafe rules."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.grievance import GrievanceCategory
from app.models.user import Department


def _parse_iso_date(value: str | None) -> tuple[date | None, bool]:
    if not value:
        return None, True
    try:
        return date.fromisoformat(value.strip()), True
    except ValueError:
        return None, False


async def validate_safety(
    parsed: dict[str, Any],
    *,
    db: AsyncSession | None = None,
) -> list[dict[str, Any]]:
    """Validate semantic, referential, threshold, and safety constraints."""
    errors: list[dict[str, Any]] = []

    departments = parsed.get("departments", [])
    fields = parsed.get("fields", [])
    rules = parsed.get("rules", [])

    # 1. Duplicate departments
    seen_dept_codes: set[str] = set()
    for dept in departments:
        code = dept["code"]
        if code in seen_dept_codes:
            errors.append(
                {
                    "file": "departments.csv",
                    "line": dept["line"],
                    "code": "duplicate_department",
                    "reason": f"duplicate department code {code!r}",
                }
            )
        seen_dept_codes.add(code)

    # Load known DB departments & protected categories if db is provided
    db_dept_codes: set[str] = set()
    db_dept_ids: set[str] = set()
    protected_categories: set[str] = set()
    if db is not None:
        dept_rows = (await db.execute(select(Department))).scalars().all()
        for d in dept_rows:
            db_dept_codes.add(d.code)
            db_dept_ids.add(str(d.id))
        cat_rows = (await db.execute(select(GrievanceCategory))).scalars().all()
        for c in cat_rows:
            if c.sensitive or c.identity_hiding or not c.allow_auto_resolve:
                protected_categories.add(c.id)

    known_depts = seen_dept_codes | db_dept_codes | db_dept_ids

    # 2. Duplicate policy fields
    defined_fields_by_cat: dict[str, set[str]] = {}
    all_defined_fields: set[str] = set()
    for fld in fields:
        cat_id = fld["category_id"]
        fname = fld["field_name"]
        cat_set = defined_fields_by_cat.setdefault(cat_id, set())
        if fname in cat_set:
            errors.append(
                {
                    "file": "fields.csv",
                    "line": fld["line"],
                    "code": "duplicate_field",
                    "reason": f"duplicate field {fname!r} for category {cat_id!r}",
                }
            )
        cat_set.add(fname)
        all_defined_fields.add(fname)

    # 3. Rule-level validation
    seen_rule_ids: set[str] = set()
    seen_cat_taluka: set[tuple[str, str | None]] = set()
    for rule in rules:
        line_no = rule["line"]
        cat_id = rule["category_id"]
        taluka = rule.get("taluka")
        rule_id = rule.get("rule_id")

        if rule_id:
            if rule_id in seen_rule_ids:
                errors.append(
                    {
                        "file": "rules.csv",
                        "line": line_no,
                        "code": "duplicate_id",
                        "reason": f"{rule_id} appears twice",
                    }
                )
            seen_rule_ids.add(rule_id)

        key = (cat_id, taluka)
        if key in seen_cat_taluka:
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "conflicting_rule",
                    "reason": f"conflicting rule for category {cat_id!r}, taluka {taluka!r}",
                }
            )
        seen_cat_taluka.add(key)

        dept_ref = rule.get("department_code")
        if dept_ref and known_depts and dept_ref not in known_depts:
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "unknown_department",
                    "reason": f"points to unknown department {dept_ref!r}",
                }
            )

        for req_f in rule.get("required_fields", []):
            cat_fields = defined_fields_by_cat.get(cat_id, set()) | all_defined_fields
            if req_f not in cat_fields:
                errors.append(
                    {
                        "file": "rules.csv",
                        "line": line_no,
                        "code": "unknown_field",
                        "reason": f"requires {req_f!r}, which is not in fields.csv",
                    }
                )

        sla_days = rule.get("sla_days")
        if sla_days is not None and (sla_days <= 0 or sla_days > 365):
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "invalid_threshold",
                    "reason": f"sla_days must be between 1 and 365, got {sla_days}",
                }
            )

        eff_from, from_ok = _parse_iso_date(rule.get("effective_from"))
        eff_to, to_ok = _parse_iso_date(rule.get("effective_to"))
        if not from_ok or not to_ok:
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "invalid_effective_date",
                    "reason": "effective_from/effective_to must be ISO YYYY-MM-DD",
                }
            )
        elif eff_from and eff_to and eff_from > eff_to:
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "invalid_effective_date",
                    "reason": "effective_from cannot be after effective_to",
                }
            )

        is_protected = bool(rule.get("protected")) or (cat_id in protected_categories)
        if is_protected and rule.get("allow_auto_resolve") is True:
            errors.append(
                {
                    "file": "rules.csv",
                    "line": line_no,
                    "code": "unsafe_closure",
                    "reason": f"category {cat_id!r} is protected and cannot allow auto-resolution",
                }
            )

    return errors
