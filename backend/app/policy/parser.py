"""Policy CSV parser: parse departments, fields, and local rules with line tracking."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from typing import Any

IGNORED_POLICY_FILES = frozenset({"cases.csv", "policy_cases.csv"})
SUPPORTED_EVIDENCE_MODES = frozenset({"none", "work_note", "paired_photos"})
SUPPORTED_FIELD_TYPES = frozenset({"text", "number", "boolean", "select", "date"})


def parse_csv(content: str) -> list[dict[str, str]]:
    """Parse CSV content into a list of stripped row dicts."""
    cleaned = content.lstrip("\ufeff").strip()
    if not cleaned:
        return []
    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return []
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        normalized: dict[str, str] = {}
        for key, val in raw_row.items():
            if key is None:
                continue
            normalized[key.strip()] = val.strip() if isinstance(val, str) else ""
        rows.append(normalized)
    return rows


def _parse_bool(raw: str | None, *, default: bool = False) -> tuple[bool, bool]:
    """Return (parsed_bool, is_valid)."""
    if raw is None or raw.strip() == "":
        return default, True
    lowered = raw.strip().lower()
    if lowered in {"true", "1", "yes", "y"}:
        return True, True
    if lowered in {"false", "0", "no", "n"}:
        return False, True
    return default, False


def _parse_int(raw: str | None) -> tuple[int | None, bool]:
    if raw is None or raw.strip() == "":
        return None, True
    try:
        return int(raw.strip()), True
    except ValueError:
        return None, False


def _parse_escalation_hours(raw: str | None) -> tuple[list[int], bool]:
    if raw is None or raw.strip() == "":
        return [], True
    parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
    hours: list[int] = []
    for part in parts:
        try:
            val = int(part)
        except ValueError:
            return [], False
        if val <= 0:
            return [], False
        hours.append(val)
    return hours, True


def _iter_csv_rows(
    filename: str,
    content: str,
    required_columns: set[str],
    errors: list[dict[str, Any]],
) -> list[tuple[int, dict[str, str]]]:
    cleaned = content.lstrip("\ufeff").strip()
    if not cleaned:
        errors.append(
            {
                "file": filename,
                "line": 1,
                "code": "empty_file",
                "reason": f"{filename} is empty",
            }
        )
        return []

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        errors.append(
            {
                "file": filename,
                "line": 1,
                "code": "missing_header",
                "reason": f"{filename} is missing a CSV header",
            }
        )
        return []

    headers = {h.strip() for h in reader.fieldnames if h}
    missing = sorted(required_columns - headers)
    if missing:
        errors.append(
            {
                "file": filename,
                "line": 1,
                "code": "missing_columns",
                "reason": f"{filename} missing required columns: {', '.join(missing)}",
            }
        )
        return []

    parsed_rows: list[tuple[int, dict[str, str]]] = []
    for idx, raw_row in enumerate(reader, start=2):
        if None in raw_row:
            errors.append(
                {
                    "file": filename,
                    "line": idx,
                    "code": "malformed_row",
                    "reason": "row has extra columns not matching header",
                }
            )
            continue
        row = {
            k.strip(): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if not any(row.values()):
            continue
        parsed_rows.append((idx, row))
    return parsed_rows


def compute_policy_content_hash(files: dict[str, str]) -> str:
    """Compute a deterministic SHA-256 hash of policy files (excluding test cases)."""
    normalized = {
        name: content.lstrip("\ufeff").replace("\r\n", "\n").strip()
        for name, content in sorted(files.items())
        if name not in IGNORED_POLICY_FILES
    }
    canonical = json.dumps(normalized, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_policy_bundle(files: dict[str, str]) -> dict[str, Any]:
    """Parse departments.csv, fields.csv, and rules.csv with line-level error reporting."""
    errors: list[dict[str, Any]] = []
    departments: list[dict[str, Any]] = []
    fields: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []

    if not isinstance(files, dict):
        return {
            "departments": [],
            "fields": [],
            "rules": [],
            "errors": [{"file": "bundle", "line": 1, "code": "invalid_bundle", "reason": "files must be a mapping"}],
            "content_hash": "",
        }

    for name, content in sorted(files.items()):
        if name in IGNORED_POLICY_FILES:
            continue
        if not isinstance(content, str):
            errors.append({"file": name, "line": 1, "code": "invalid_content", "reason": "file content must be text"})
            continue

        if name == "departments.csv":
            for line_no, row in _iter_csv_rows(name, content, {"code", "name"}, errors):
                code = row.get("code", "")
                dept_name = row.get("name", "")
                if not code or not dept_name:
                    errors.append(
                        {"file": name, "line": line_no, "code": "missing_value", "reason": "code and name are required"}
                    )
                    continue
                is_active, active_ok = _parse_bool(row.get("is_active"), default=True)
                if not active_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_boolean", "reason": "invalid is_active value"}
                    )
                    continue
                departments.append(
                    {
                        "line": line_no,
                        "code": code,
                        "name": dept_name,
                        "jurisdiction": row.get("jurisdiction") or None,
                        "is_active": is_active,
                    }
                )

        elif name == "fields.csv":
            for line_no, row in _iter_csv_rows(name, content, {"category_id", "field_name"}, errors):
                cat_id = row.get("category_id", "")
                field_name = row.get("field_name", "")
                if not cat_id or not field_name:
                    errors.append(
                        {"file": name, "line": line_no, "code": "missing_value", "reason": "category_id and field_name are required"}
                    )
                    continue
                field_type = (row.get("field_type") or "text").lower()
                if field_type not in SUPPORTED_FIELD_TYPES:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_field_type", "reason": f"unsupported field_type: {field_type}"}
                    )
                    continue
                required, req_ok = _parse_bool(row.get("required"), default=False)
                if not req_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_boolean", "reason": "invalid required flag"}
                    )
                    continue
                fields.append(
                    {
                        "line": line_no,
                        "category_id": cat_id,
                        "field_name": field_name,
                        "field_type": field_type,
                        "required": required,
                    }
                )

        elif name == "rules.csv":
            for line_no, row in _iter_csv_rows(name, content, {"category_id"}, errors):
                cat_id = row.get("category_id", "")
                if not cat_id:
                    errors.append(
                        {"file": name, "line": line_no, "code": "missing_value", "reason": "category_id is required"}
                    )
                    continue

                sla_days, sla_ok = _parse_int(row.get("sla_days"))
                if not sla_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_sla_days", "reason": "sla_days must be an integer"}
                    )
                    continue

                review_required, rev_ok = _parse_bool(row.get("review_required"), default=False)
                if not rev_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_boolean", "reason": "invalid review_required flag"}
                    )
                    continue

                allow_auto_resolve: bool | None = None
                if row.get("allow_auto_resolve", "") != "":
                    parsed_auto, auto_ok = _parse_bool(row.get("allow_auto_resolve"), default=False)
                    if not auto_ok:
                        errors.append(
                            {"file": name, "line": line_no, "code": "invalid_boolean", "reason": "invalid allow_auto_resolve flag"}
                        )
                        continue
                    allow_auto_resolve = parsed_auto

                protected, prot_ok = _parse_bool(row.get("protected"), default=False)
                if not prot_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_boolean", "reason": "invalid protected flag"}
                    )
                    continue

                evidence_mode = (row.get("evidence_mode") or "none").lower()
                if evidence_mode not in SUPPORTED_EVIDENCE_MODES:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_evidence_mode", "reason": f"unsupported evidence_mode: {evidence_mode}"}
                    )
                    continue

                esc_hours, esc_ok = _parse_escalation_hours(row.get("escalation_hours"))
                if not esc_ok:
                    errors.append(
                        {"file": name, "line": line_no, "code": "invalid_escalation_hours", "reason": "escalation_hours must be positive integers"}
                    )
                    continue

                req_fields_raw = row.get("required_fields", "")
                req_fields = [f.strip() for f in req_fields_raw.replace(";", ",").split(",") if f.strip()]

                rules.append(
                    {
                        "line": line_no,
                        "rule_id": row.get("rule_id") or row.get("row_id") or None,
                        "category_id": cat_id,
                        "taluka": row.get("taluka") or None,
                        "department_code": row.get("department_code") or row.get("department_id") or None,
                        "sla_days": sla_days,
                        "review_required": review_required,
                        "allow_auto_resolve": allow_auto_resolve,
                        "protected": protected,
                        "evidence_mode": evidence_mode,
                        "escalation_hours": esc_hours,
                        "required_fields": req_fields,
                        "effective_from": row.get("effective_from") or None,
                        "effective_to": row.get("effective_to") or None,
                    }
                )
        else:
            errors.append(
                {"file": name, "line": 1, "code": "unknown_file", "reason": f"unsupported policy file: {name}"}
            )

    return {
        "departments": departments,
        "fields": fields,
        "rules": rules,
        "errors": errors,
        "content_hash": compute_policy_content_hash(files),
    }
