"""Policy module: parse, validate, and atomically activate policy updates (Extension 1)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID
from weakref import WeakKeyDictionary

from sqlalchemy import desc, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.grievance import (
    Grievance,
    GrievanceCategory,
    LocalRule,
    PolicyEvaluation,
    PolicyField,
    PolicyVersion,
    WorkOrder,
)
from app.models.user import Department
from app.policy.parser import parse_policy_bundle
from app.policy.rules import apply_local_rule
from app.policy.validator import validate_safety

_ACTIVATION_LOCKS: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()
_CLOSED_STATUSES = frozenset({"RESOLVED", "CLOSED", "REJECTED"})


def _get_activation_lock() -> asyncio.Lock:
    """Return an asyncio.Lock bound to the current running event loop."""
    loop = asyncio.get_running_loop()
    lock = _ACTIVATION_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _ACTIVATION_LOCKS[loop] = lock
    return lock


async def parse_policy_files(files: dict[str, str]) -> dict[str, Any]:
    """Parse policy CSV file contents into structured data."""
    return parse_policy_bundle(files)


async def validate_policy_update(
    parsed: dict[str, Any],
    *,
    db: AsyncSession | None = None,
) -> tuple[bool, list[dict[str, Any]]]:
    """Validate a parsed policy update without applying it."""
    errors = list(parsed.get("errors", []))
    if not parsed.get("departments") and not parsed.get("rules") and not parsed.get("fields"):
        errors.append(
            {
                "file": "departments.csv",
                "line": 1,
                "code": "empty_policy",
                "reason": "no departments, fields, or rules defined",
            }
        )
    elif not parsed.get("departments") and db is None:
        errors.append(
            {
                "file": "departments.csv",
                "line": 1,
                "code": "missing_departments",
                "reason": "no departments defined",
            }
        )

    errors.extend(await validate_safety(parsed, db=db))
    return (len(errors) == 0, errors)


def _next_version_label(existing_labels: list[str]) -> str:
    max_num = 0
    for lbl in existing_labels:
        if lbl.startswith("V") and lbl[1:].isdigit():
            max_num = max(max_num, int(lbl[1:]))
    return f"V{max_num + 1}"


async def activate_policy_update(
    parsed: dict[str, Any],
    actor_id: str,
    *,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Validate and atomically activate a policy update in a single transaction."""
    async with _get_activation_lock():
        valid, errors = await validate_policy_update(parsed, db=db)
        if not valid:
            return {
                "activated": False,
                "already_active": False,
                "errors": errors,
                "reason": "validation_failed",
            }

        if db is None:
            raise RuntimeError("Database session is required for persistent policy activation")

        content_hash = parsed.get("content_hash") or ""
        now = datetime.now(UTC)
        actor_uuid = UUID(str(actor_id)) if actor_id else None

        try:
            # Cross-worker DB-level advisory lock on PostgreSQL (handles cold-start V0 -> V1)
            get_bind = getattr(db, "get_bind", None)
            bind = get_bind() if callable(get_bind) else None
            if bind is not None and bind.dialect.name == "postgresql":
                await db.execute(text("SELECT pg_advisory_xact_lock(74019283)"))

            # Lock existing active version row(s) to serialize concurrent DB activations
            active_rows = (
                await db.execute(
                    select(PolicyVersion)
                    .where(PolicyVersion.status == "active")
                    .order_by(desc(PolicyVersion.activated_at))
                    .with_for_update()
                )
            ).scalars().all()

            if active_rows and content_hash and active_rows[0].content_hash == content_hash:
                return {
                    "activated": True,
                    "already_active": True,
                    "version": active_rows[0].version_label,
                    "version_id": str(active_rows[0].id),
                    "content_hash": content_hash,
                    "actor_id": actor_id,
                    "reevaluated_cases": 0,
                    "reason": "already active",
                }

            all_versions = (
                await db.execute(select(PolicyVersion))
            ).scalars().all()
            next_label = _next_version_label([v.version_label for v in all_versions])

            for prev in active_rows:
                prev.status = "superseded"

            new_version = PolicyVersion(
                version_label=next_label,
                content_hash=content_hash or next_label,
                status="active",
                errors=[],
                activated_at=now,
                activated_by_profile_id=actor_uuid,
            )
            db.add(new_version)
            await db.flush()

            # Resolve / create departments from departments.csv
            dept_by_code: dict[str, Department] = {
                d.code: d for d in (await db.execute(select(Department))).scalars().all()
            }
            dept_by_id: dict[str, Department] = {str(d.id): d for d in dept_by_code.values()}

            for dept_row in parsed.get("departments", []):
                code = dept_row["code"]
                existing_dept = dept_by_code.get(code)
                if existing_dept is None:
                    existing_dept = Department(
                        code=code,
                        name=dept_row["name"],
                        jurisdiction=dept_row.get("jurisdiction"),
                        is_active=dept_row.get("is_active", True),
                    )
                    db.add(existing_dept)
                    await db.flush()
                    dept_by_code[code] = existing_dept
                    dept_by_id[str(existing_dept.id)] = existing_dept
                else:
                    existing_dept.name = dept_row["name"]
                    if dept_row.get("jurisdiction") is not None:
                        existing_dept.jurisdiction = dept_row["jurisdiction"]
                    existing_dept.is_active = dept_row.get("is_active", True)

            # Insert PolicyFields
            for fld in parsed.get("fields", []):
                db.add(
                    PolicyField(
                        policy_version_id=new_version.id,
                        category_id=fld["category_id"],
                        field_name=fld["field_name"],
                        field_type=fld.get("field_type", "text"),
                        required=bool(fld.get("required", False)),
                    )
                )

            # Insert LocalRules
            inserted_rules: list[LocalRule] = []
            for rule in parsed.get("rules", []):
                dept_ref = rule.get("department_code")
                resolved_dept_id = None
                if dept_ref:
                    dept_obj = dept_by_code.get(dept_ref) or dept_by_id.get(dept_ref)
                    if dept_obj is not None:
                        resolved_dept_id = dept_obj.id

                lr = LocalRule(
                    policy_version_id=new_version.id,
                    category_id=rule["category_id"],
                    taluka=rule.get("taluka"),
                    department_id=resolved_dept_id,
                    sla_days=rule.get("sla_days"),
                    review_required=bool(rule.get("review_required", False)),
                    evidence_mode=rule.get("evidence_mode", "none"),
                    escalation_hours=list(rule.get("escalation_hours", [])),
                )
                db.add(lr)
                inserted_rules.append(lr)

            await db.flush()

            # Re-evaluate open grievances (preserve completed cases untouched)
            categories = {
                c.id: c for c in (await db.execute(select(GrievanceCategory))).scalars().all()
            }
            open_grievances = (
                await db.execute(
                    select(Grievance).where(Grievance.status.notin_(list(_CLOSED_STATUSES)))
                )
            ).scalars().all()

            reevaluated = 0
            for g in open_grievances:
                cat = categories.get(g.category_id) if g.category_id else None
                master_dept = str(cat.department_id) if cat and cat.department_id else (
                    str(g.current_department_id) if g.current_department_id else None
                )
                master_sla = cat.sla_days if cat else None

                matched_rule = next(
                    (
                        r
                        for r in inserted_rules
                        if r.category_id == g.category_id and g.taluka and r.taluka == g.taluka
                    ),
                    None,
                ) or next(
                    (
                        r
                        for r in inserted_rules
                        if r.category_id == g.category_id and r.taluka is None
                    ),
                    None,
                )
                eff_dept, eff_sla = apply_local_rule(
                    category_id=g.category_id or "",
                    taluka=g.taluka,
                    department_id=master_dept,
                    sla_days=master_sla,
                    local_rule=matched_rule,
                )
                is_sensitive = bool(g.sensitive or (cat.sensitive if cat else False))
                review_req = bool(
                    is_sensitive
                    or (cat.identity_hiding if cat else False)
                    or (not cat.allow_auto_resolve if cat else True)
                    or (matched_rule.review_required if matched_rule else False)
                )
                route = (
                    "SENSITIVE_REVIEW"
                    if is_sensitive
                    else ("HUMAN_REVIEW" if review_req else "AUTO_ASSIGN")
                )

                eff_dept_uuid = UUID(eff_dept) if eff_dept else None
                prev_dept_uuid = g.current_department_id
                db.add(
                    PolicyEvaluation(
                        grievance_id=g.id,
                        policy_version_id=new_version.id,
                        effective_route=route,
                        department_id=eff_dept_uuid,
                        sla_days=eff_sla,
                        sensitive=is_sensitive,
                    )
                )
                if eff_dept_uuid is not None:
                    if prev_dept_uuid is not None and prev_dept_uuid != eff_dept_uuid:
                        old_orders = (
                            await db.execute(
                                select(WorkOrder).where(
                                    WorkOrder.grievance_id == g.id,
                                    WorkOrder.department_id == prev_dept_uuid,
                                    WorkOrder.status.notin_(["STOPPED", "COMPLETED", "CANCELLED"]),
                                )
                            )
                        ).scalars().all()
                        for old_wo in old_orders:
                            old_wo.status = "STOPPED"
                            old_wo.instructions = (
                                f"Stop notice: reassigned under policy {next_label}"
                            )
                        db.add(
                            WorkOrder(
                                grievance_id=g.id,
                                department_id=eff_dept_uuid,
                                idempotency_key=f"policy:{new_version.id}:g:{g.id}",
                                status="CREATED",
                                instructions=f"Assigned under policy {next_label}",
                                payload={"policy_version": next_label, "previous_department_id": str(prev_dept_uuid)},
                            )
                        )
                    g.current_department_id = eff_dept_uuid
                if eff_sla is not None and g.submitted_at is not None:
                    base_dt = g.submitted_at if g.submitted_at.tzinfo else g.submitted_at.replace(tzinfo=UTC)
                    g.sla_due_at = base_dt + timedelta(days=eff_sla)
                reevaluated += 1

            db.add(
                AuditLog(
                    actor_type="admin",
                    actor_id=str(actor_uuid) if actor_uuid else (str(actor_id) if actor_id else None),
                    action="policy:activate",
                    entity_type="policy_version",
                    entity_id=str(new_version.id),
                    after_state={
                        "version_label": next_label,
                        "content_hash": new_version.content_hash,
                        "reevaluated_cases": reevaluated,
                    },
                )
            )
            version_label = new_version.version_label
            version_id = str(new_version.id)
            saved_hash = new_version.content_hash
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return {
            "activated": True,
            "already_active": False,
            "version": version_label,
            "version_id": version_id,
            "content_hash": saved_hash,
            "actor_id": actor_id,
            "reevaluated_cases": reevaluated,
            "reason": "policy activated successfully",
        }
