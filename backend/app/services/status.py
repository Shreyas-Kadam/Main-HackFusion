"""Status transition domain service."""

from __future__ import annotations

VALID_TRANSITIONS: dict[str, list[str]] = {
    "SUBMITTED": ["IN_REVIEW", "ASSIGNED", "REOPENED"],
    "IN_REVIEW": ["ASSIGNED", "IN_PROGRESS", "REOPENED"],
    "ASSIGNED": ["IN_PROGRESS", "IN_REVIEW", "REOPENED"],
    "IN_PROGRESS": ["RESOLVED", "REOPENED"],
    "RESOLVED": ["CLOSED", "REOPENED"],
    "CLOSED": ["REOPENED"],
    "REOPENED": ["IN_REVIEW", "ASSIGNED", "IN_PROGRESS"],
}


def is_valid_transition(from_status: str, to_status: str) -> bool:
    return to_status in VALID_TRANSITIONS.get(from_status, [])
