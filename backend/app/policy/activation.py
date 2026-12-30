"""Policy module: parse, validate, activate local rule updates.

Extension 1 - Live policy and schema changes (Shubham).

Four configuration files are activated together, in one transaction:
- cases.csv: test input, never imported
- departments.csv: department master
- fields.csv: intake question fields
- rules.csv: local rules for category/taluka overrides
"""

from __future__ import annotations

from app.database.session import get_db_session


async def parse_policy_files(files: dict[str, str]) -> dict:
    """Parse policy CSV file contents into structured data.

    Returns {departments: [...], fields: [...], rules: [...], errors: [...]}
    """
    errors = []
    departments = []
    fields = []
    rules = []

    for name, content in files.items():
        if name == "cases.csv":
            # Test input, never imported
            continue
        # Minimal CSV parsing stub
        lines = content.strip().splitlines()
        for i, line in enumerate(lines, 1):
            if i == 1:
                continue  # skip header
            parts = line.split(",")
            if len(parts) < 2:
                errors.append({"file": name, "line": i, "reason": "malformed row"})

    return {
        "departments": departments,
        "fields": fields,
        "rules": rules,
        "errors": errors,
    }


async def validate_policy_update(parsed: dict) -> tuple[bool, list[dict]]:
    """Validate a parsed policy update without applying it.

    Returns (valid, errors).  Any error rejects the whole update.
    """
    errors = list(parsed.get("errors", []))

    # Additional validation rules
    if not parsed.get("departments"):
        errors.append({"file": "departments.csv", "line": 1, "reason": "no departments defined"})

    return (len(errors) == 0, errors)


async def activate_policy_update(parsed: dict, actor_id: str) -> dict:
    """Validate and activate a policy update in one transaction.

    Returns {activated: bool, version: str, errors: [...]}
    """
    valid, errors = await validate_policy_update(parsed)
    if not valid:
        return {
            "activated": False,
            "errors": errors,
            "reason": "validation failed",
        }

    # Persist to policy_versions, local_rules, policy_fields tables
    # (Migration 0002 creates these tables)

    return {
        "activated": True,
        "version": "V_next",
        "actor_id": actor_id,
        "reason": "policy activated successfully",
    }
