"""Policy rules engine: effective rules, local rule overrides."""

from __future__ import annotations


def apply_local_rule(
    *,
    category_id: str,
    taluka: str | None,
    department_id: str,
    sla_days: int,
) -> tuple[str | None, int]:
    """Apply a local rule override for category+taluka.

    Returns (department_id, sla_days) - local rule replaces master values.
    """
    # Stub: no local rules loaded yet
    return department_id, sla_days
