"""Policy parser: load CSV files into structured data."""

from __future__ import annotations


def parse_csv(content: str) -> list[dict]:
    """Parse CSV content into a list of dicts."""
    lines = content.strip().splitlines()
    if not lines:
        return []
    header = lines[0].split(",")
    rows = []
    for line in lines[1:]:
        parts = line.split(",")
        rows.append(dict(zip(header, parts)))
    return rows
