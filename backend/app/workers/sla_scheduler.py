"""Phase 6 background workers: SLA scans, citizen reminders, and missed-deadline escalations."""

from __future__ import annotations

import asyncio
import logging
import socket
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4
from weakref import WeakKeyDictionary

from sqlalchemy import desc, select, text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.rule_based.escalation import advance_escalation_level
from app.config.settings import get_settings
from app.core.clock import async_now
from app.database.session import get_db_session
from app.models.audit import ScheduledJobRun
from app.models.grievance import (
    EscalationTrigger,
    Grievance,
    GrievanceDeadline,
    LocalRule,
    PolicyVersion,
    SlaEscalation,
)
from app.models.recurrence import Reminder
from app.repositories.escalation import create_sla_escalation
from app.services.audit import write_audit
from app.services.notification import create_notification
from app.services.reminders import create_reminder

logger = logging.getLogger(__name__)

_ELIGIBLE_OPEN_STATUSES = ("SUBMITTED", "IN_REVIEW", "ASSIGNED", "IN_PROGRESS")
_SLA_SCAN_LOCK_ID = 74060001
_REMINDER_LOCK_ID = 74060002
_JOB_LOCKS: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]] = (
    WeakKeyDictionary()
)


class TransientJobError(RuntimeError):
    """Retryable transient error during background job execution."""


class PermanentJobError(ValueError):
    """Non-retryable permanent error (validation, authorization, configuration)."""


def _get_job_lock(job_name: str) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    per_loop = _JOB_LOCKS.get(loop)
    if per_loop is None:
        per_loop = {}
        _JOB_LOCKS[loop] = per_loop
    lock = per_loop.get(job_name)
    if lock is None:
        lock = asyncio.Lock()
        per_loop[job_name] = lock
    return lock


def _instance_id() -> str:
    return f"{socket.gethostname()}:{id(asyncio.get_running_loop())}"


async def _try_acquire_pg_lock(session: AsyncSession, lock_id: int) -> bool:
    """Acquire a transaction-scoped PostgreSQL advisory lock if running on PostgreSQL."""
    get_bind = getattr(session, "get_bind", None)
    bind = get_bind() if callable(get_bind) else None
    if bind is None or bind.dialect.name != "postgresql":
        return True
    res = await session.execute(
        text("SELECT pg_try_advisory_xact_lock(:lock_id)"),
        {"lock_id": lock_id},
    )
    return bool(res.scalar())


@asynccontextmanager
async def _isolated_record_tx(session: AsyncSession):
    """Isolate per-record writes so one failure cannot corrupt other records."""
    if hasattr(session, "begin_nested"):
        async with session.begin_nested():
            yield
    else:
        yield


def _is_transient_exception(exc: Exception) -> bool:
    if isinstance(exc, (PermanentJobError, ValueError, PermissionError, TypeError)):
        return False
    return isinstance(exc, (TransientJobError, OperationalError, TimeoutError, OSError))


async def run_with_retry[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int | None = None,
    backoff_seconds: float | None = None,
    job_name: str = "background_job",
) -> tuple[T, int]:
    """Execute ``operation`` with bounded retries for transient errors only.

    Returns ``(result, attempt_count)``.
    """
    settings = get_settings()
    retries = settings.scheduler_max_retries if max_retries is None else max_retries
    backoff = (
        settings.scheduler_retry_backoff_seconds
        if backoff_seconds is None
        else backoff_seconds
    )

    attempt = 0
    while True:
        attempt += 1
        try:
            return await operation(), attempt
        except Exception as exc:
            if not _is_transient_exception(exc) or attempt > retries:
                logger.warning(
                    "Background job %s failed on attempt %d/%d (%s)",
                    job_name,
                    attempt,
                    retries + 1,
                    type(exc).__name__,
                )
                raise
            delay = backoff * (2 ** (attempt - 1))
            logger.info(
                "Retrying background job %s (attempt %d/%d) after %.2fs due to %s",
                job_name,
                attempt + 1,
                retries + 1,
                delay,
                type(exc).__name__,
            )
            if delay > 0:
                await asyncio.sleep(delay)


async def _record_job_run(
    session: AsyncSession,
    *,
    job_type: str,
    execution_key: str,
    status: str,
    attempt_count: int,
    scanned: int,
    processed: int,
    skipped: int,
    failed: int,
    started_at: datetime,
    completed_at: datetime,
    error_summary: str | None = None,
    details: dict[str, Any] | None = None,
) -> ScheduledJobRun:
    existing = (
        await session.execute(
            select(ScheduledJobRun).where(ScheduledJobRun.execution_key == execution_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.status in {"RUNNING", "FAILED", "ABANDONED"}:
            existing.status = status
            existing.attempt_count = max(existing.attempt_count, attempt_count)
            existing.scanned_count = scanned
            existing.processed_count = processed
            existing.skipped_count = skipped
            existing.failed_count = failed
            existing.error_summary = error_summary
            existing.details = details or {}
            existing.completed_at = completed_at
            await session.flush()
        return existing

    run = ScheduledJobRun(
        job_type=job_type,
        execution_key=execution_key,
        status=status,
        instance_id=_instance_id(),
        attempt_count=attempt_count,
        scanned_count=scanned,
        processed_count=processed,
        skipped_count=skipped,
        failed_count=failed,
        error_summary=error_summary,
        details=details or {},
        started_at=started_at,
        completed_at=completed_at,
    )
    session.add(run)
    await session.flush()
    return run


async def recover_stale_job_runs(
    session: AsyncSession,
    *,
    now: datetime,
    lease_seconds: int | None = None,
) -> int:
    """Mark expired RUNNING job records as ABANDONED after lease timeout."""
    settings = get_settings()
    lease = settings.scheduler_lock_lease_seconds if lease_seconds is None else lease_seconds
    cutoff = (now if now.tzinfo else now.replace(tzinfo=UTC)) - timedelta(seconds=lease)
    running = (
        await session.execute(
            select(ScheduledJobRun).where(ScheduledJobRun.status == "RUNNING")
        )
    ).scalars().all()
    recovered = 0
    for row in running:
        started = row.started_at if row.started_at.tzinfo else row.started_at.replace(tzinfo=UTC)
        if started < cutoff:
            row.status = "ABANDONED"
            row.completed_at = now
            row.error_summary = "lease expired / worker crashed"
            recovered += 1
    if recovered:
        await session.flush()
    return recovered


async def _get_escalation_hours_for_grievance(
    session: AsyncSession,
    grievance: Grievance,
) -> list[int]:
    """Read escalation_hours from active PolicyVersion's LocalRule if available."""
    active_pv = (
        await session.execute(
            select(PolicyVersion)
            .where(PolicyVersion.status == "active")
            .order_by(desc(PolicyVersion.activated_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if active_pv is None or not grievance.category_id:
        return [24, 12]

    rule = (
        await session.execute(
            select(LocalRule)
            .where(
                LocalRule.policy_version_id == active_pv.id,
                LocalRule.category_id == grievance.category_id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if rule is not None and rule.escalation_hours:
        return [int(h) for h in rule.escalation_hours]
    return [24, 12]


async def _escalate_missed_grievance(
    session: AsyncSession,
    grievance: Grievance,
    *,
    now: datetime,
    notify_fn: Callable[..., Awaitable[Any]] = create_notification,
) -> bool:
    """Escalate a missed-SLA grievance idempotently. Returns True if escalated, False if skipped."""
    existing_escalations = (
        await session.execute(
            select(SlaEscalation)
            .where(SlaEscalation.grievance_id == grievance.id)
            .order_by(desc(SlaEscalation.escalation_level))
        )
    ).scalars().all()

    current_level = existing_escalations[0].escalation_level if existing_escalations else 0
    if current_level >= 3:
        return False

    esc_hours = await _get_escalation_hours_for_grievance(session, grievance)
    if current_level >= 1:
        last_esc = existing_escalations[0]
        last_at = (
            last_esc.created_at
            if last_esc.created_at.tzinfo
            else last_esc.created_at.replace(tzinfo=UTC)
        )
        idx = min(current_level - 1, len(esc_hours) - 1)
        cooldown_hours = esc_hours[idx]
        if now < last_at + timedelta(hours=cooldown_hours):
            return False
    next_plan = await advance_escalation_level(
        grievance_id=str(grievance.id),
        current_level=current_level,
        trigger_key=f"sla:missed:{grievance.id}:level:{current_level + 1}",
        escalation_hours=esc_hours,
    )
    new_level = int(next_plan["new_level"])
    trigger_key = str(next_plan["trigger_key"])
    idem_key = f"escalation:{grievance.id}:level:{new_level}"

    existing_trigger = (
        await session.execute(
            select(EscalationTrigger).where(EscalationTrigger.trigger_key == trigger_key)
        )
    ).scalar_one_or_none()
    existing_idem = (
        await session.execute(
            select(SlaEscalation).where(SlaEscalation.idempotency_key == idem_key)
        )
    ).scalar_one_or_none()
    if existing_trigger is not None or existing_idem is not None:
        return False

    trigger = EscalationTrigger(
        grievance_id=grievance.id,
        trigger_key=trigger_key,
        escalation_level=new_level,
        triggered_at=now,
        counted=True,
    )
    session.add(trigger)

    await create_sla_escalation(
        session,
        grievance_id=grievance.id,
        escalation_level=new_level,
        reason=f"SLA deadline missed ({next_plan['reason']})",
        triggered_by="SLA_SCAN",
        assigned_to_officer_id=grievance.current_officer_id,
        idempotency_key=idem_key,
        metadata={
            "owner_role": next_plan["owner_role"],
            "deadline_hours": next_plan["deadline_hours"],
        },
    )

    deadlines = (
        await session.execute(
            select(GrievanceDeadline).where(
                GrievanceDeadline.grievance_id == grievance.id,
                GrievanceDeadline.met.is_(False),
                GrievanceDeadline.missed_at.is_(None),
            )
        )
    ).scalars().all()
    for dl in deadlines:
        dl.missed_at = now

    if grievance.current_officer_id is not None:
        await notify_fn(
            session,
            recipient_profile_id=grievance.current_officer_id,
            event_type="sla_escalated",
            title=f"SLA Escalation (Level {new_level})",
            body=f"Grievance {grievance.tracking_no} missed its SLA deadline and escalated to {next_plan['owner_role']}.",
            grievance_id=grievance.id,
            payload={"escalation_level": new_level, "trigger_key": trigger_key},
        )

    await write_audit(
        session,
        actor_type="SYSTEM",
        actor_id="sla_scheduler",
        action="sla:escalate",
        entity_type="grievance",
        entity_id=str(grievance.id),
        after_state={"escalation_level": new_level, "trigger_key": trigger_key},
        reason="Missed SLA deadline escalated by scheduler",
    )
    return True


async def _send_approaching_sla_reminder(
    session: AsyncSession,
    grievance: Grievance,
    *,
    now: datetime,
    notify_fn: Callable[..., Awaitable[Any]] = create_notification,
) -> bool:
    """Send an at-most-once approaching-SLA reminder for an open grievance."""
    idem_key = f"reminder:approaching_sla:{grievance.id}"
    existing = (
        await session.execute(
            select(Reminder).where(Reminder.idempotency_key == idem_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False

    await create_reminder(
        session,
        reminder_type="approaching_sla",
        channel="in_app",
        grievance_id=grievance.id,
        sent_at=now,
        idempotency_key=idem_key,
    )
    await notify_fn(
        session,
        recipient_profile_id=grievance.citizen_id,
        event_type="sla_approaching",
        title="Grievance SLA Update",
        body=f"Your grievance {grievance.tracking_no} is approaching its SLA target date.",
        grievance_id=grievance.id,
        payload={"reminder_type": "approaching_sla"},
    )
    await write_audit(
        session,
        actor_type="SYSTEM",
        actor_id="sla_scheduler",
        action="sla:approaching_reminder",
        entity_type="grievance",
        entity_id=str(grievance.id),
        after_state={"reminder_type": "approaching_sla"},
    )
    return True


async def run_sla_scan(
    *,
    db: AsyncSession | None = None,
    execution_key: str | None = None,
    notify_fn: Callable[..., Awaitable[Any]] = create_notification,
    escalate_enabled: bool | None = None,
) -> dict[str, Any]:
    """Scan open grievances for approaching or breached SLA deadlines.

    Idempotent, concurrency-safe, and isolates per-record failures.
    """
    settings = get_settings()
    do_escalate = (
        settings.scheduler_escalation_enabled
        if escalate_enabled is None
        else escalate_enabled
    )
    approaching_window = timedelta(hours=settings.scheduler_approaching_sla_hours)

    async def _execute_with_session(session: AsyncSession) -> dict[str, Any]:
        started_at = await async_now()
        exec_key = execution_key or f"sla_scan:{started_at.isoformat()}:{uuid4().hex[:8]}"

        existing_run = (
            await session.execute(
                select(ScheduledJobRun).where(ScheduledJobRun.execution_key == exec_key)
            )
        ).scalar_one_or_none()
        if existing_run is not None and existing_run.status in {"COMPLETED", "PARTIAL_FAILURE"}:
            return {
                "job_run_id": str(existing_run.id),
                "execution_key": exec_key,
                "status": "already_executed",
                "scanned": existing_run.scanned_count,
                "escalated": existing_run.details.get("escalated", 0),
                "approaching_reminded": existing_run.details.get("approaching_reminded", 0),
                "skipped": existing_run.skipped_count,
                "failed": existing_run.failed_count,
            }

        async with _get_job_lock("sla_scan"):
            locked = await _try_acquire_pg_lock(session, _SLA_SCAN_LOCK_ID)
            if not locked:
                await session.rollback()
                return {
                    "execution_key": exec_key,
                    "status": "skipped_locked",
                    "scanned": 0,
                    "escalated": 0,
                    "approaching_reminded": 0,
                    "skipped": 0,
                    "failed": 0,
                }

            now = await async_now()
            await recover_stale_job_runs(session, now=now)
            result = await session.execute(
                select(Grievance).where(
                    Grievance.status.in_(list(_ELIGIBLE_OPEN_STATUSES)),
                    Grievance.sla_due_at.is_not(None),
                )
            )
            candidates = list(result.scalars().all())

            scanned = len(candidates)
            escalated = 0
            approaching_reminded = 0
            skipped = 0
            failed = 0
            error_messages: list[str] = []

            for g in candidates:
                due_at = g.sla_due_at
                if due_at is None:
                    skipped += 1
                    continue
                if due_at.tzinfo is None:
                    due_at = due_at.replace(tzinfo=UTC)
                now_cmp = now if now.tzinfo else now.replace(tzinfo=UTC)

                try:
                    async with _isolated_record_tx(session):
                        if due_at < now_cmp:
                            if do_escalate:
                                did_esc = await _escalate_missed_grievance(
                                    session, g, now=now_cmp, notify_fn=notify_fn
                                )
                                if did_esc:
                                    escalated += 1
                                else:
                                    skipped += 1
                            else:
                                skipped += 1
                        elif due_at <= now_cmp + approaching_window:
                            did_rem = await _send_approaching_sla_reminder(
                                session, g, now=now_cmp, notify_fn=notify_fn
                            )
                            if did_rem:
                                approaching_reminded += 1
                            else:
                                skipped += 1
                        else:
                            skipped += 1
                except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
                    if not hasattr(session, "begin_nested"):
                        await session.rollback()
                    if isinstance(exc, IntegrityError):
                        skipped += 1
                    else:
                        failed += 1
                        error_messages.append(f"{g.id}: {type(exc).__name__}")
                        logger.warning(
                            "SLA scan record failure for grievance %s: %s",
                            g.id,
                            type(exc).__name__,
                        )

            completed_at = await async_now()
            processed = escalated + approaching_reminded
            run_status = "PARTIAL_FAILURE" if failed > 0 else "COMPLETED"
            job_run = await _record_job_run(
                session,
                job_type="sla_scan",
                execution_key=exec_key,
                status=run_status,
                attempt_count=1,
                scanned=scanned,
                processed=processed,
                skipped=skipped,
                failed=failed,
                started_at=started_at,
                completed_at=completed_at,
                error_summary="; ".join(error_messages[:5]) if error_messages else None,
                details={
                    "escalated": escalated,
                    "approaching_reminded": approaching_reminded,
                },
            )
            job_run_id = str(job_run.id)
            await session.commit()

            return {
                "job_run_id": job_run_id,
                "execution_key": exec_key,
                "status": run_status,
                "scanned": scanned,
                "escalated": escalated,
                "approaching_reminded": approaching_reminded,
                "skipped": skipped,
                "failed": failed,
            }

    if db is not None:
        return await _execute_with_session(db)

    async for session in get_db_session():
        return await _execute_with_session(session)

    raise RuntimeError("database session unavailable for SLA scan")


async def run_citizen_reminders(
    *,
    db: AsyncSession | None = None,
    execution_key: str | None = None,
    notify_fn: Callable[..., Awaitable[Any]] = create_notification,
) -> dict[str, Any]:
    """Send idempotent reminders to silent citizens with unconfirmed resolved grievances."""
    settings = get_settings()
    silent_cutoff_delta = timedelta(hours=settings.scheduler_silent_citizen_hours)

    async def _execute_with_session(session: AsyncSession) -> dict[str, Any]:
        started_at = await async_now()
        exec_key = (
            execution_key or f"citizen_reminders:{started_at.isoformat()}:{uuid4().hex[:8]}"
        )

        existing_run = (
            await session.execute(
                select(ScheduledJobRun).where(ScheduledJobRun.execution_key == exec_key)
            )
        ).scalar_one_or_none()
        if existing_run is not None and existing_run.status in {"COMPLETED", "PARTIAL_FAILURE"}:
            return {
                "job_run_id": str(existing_run.id),
                "execution_key": exec_key,
                "status": "already_executed",
                "scanned": existing_run.scanned_count,
                "reminded": existing_run.processed_count,
                "skipped": existing_run.skipped_count,
                "failed": existing_run.failed_count,
            }

        async with _get_job_lock("citizen_reminders"):
            locked = await _try_acquire_pg_lock(session, _REMINDER_LOCK_ID)
            if not locked:
                await session.rollback()
                return {
                    "execution_key": exec_key,
                    "status": "skipped_locked",
                    "scanned": 0,
                    "reminded": 0,
                    "skipped": 0,
                    "failed": 0,
                }

            now = await async_now()
            await recover_stale_job_runs(session, now=now)
            now_cmp = now if now.tzinfo else now.replace(tzinfo=UTC)
            cutoff = now_cmp - silent_cutoff_delta

            result = await session.execute(
                select(Grievance).where(
                    Grievance.status == "RESOLVED",
                    Grievance.resolved_at.is_not(None),
                )
            )
            candidates = list(result.scalars().all())

            scanned = len(candidates)
            reminded = 0
            skipped = 0
            failed = 0
            error_messages: list[str] = []

            for g in candidates:
                resolved_at = g.resolved_at
                if resolved_at is None:
                    skipped += 1
                    continue
                if resolved_at.tzinfo is None:
                    resolved_at = resolved_at.replace(tzinfo=UTC)
                if resolved_at >= cutoff:
                    skipped += 1
                    continue

                idem_key = f"reminder:silent_confirmation:{g.id}"
                existing_rem = (
                    await session.execute(
                        select(Reminder).where(Reminder.idempotency_key == idem_key)
                    )
                ).scalar_one_or_none()
                if existing_rem is not None:
                    skipped += 1
                    continue

                try:
                    async with _isolated_record_tx(session):
                        await notify_fn(
                            session,
                            recipient_profile_id=g.citizen_id,
                            event_type="citizen_reminder",
                            title="Please Confirm Resolution",
                            body=f"Your grievance {g.tracking_no} was marked resolved. Please confirm if the issue is fixed.",
                            grievance_id=g.id,
                            payload={"reminder_type": "silent_confirmation"},
                        )
                        await create_reminder(
                            session,
                            reminder_type="silent_confirmation",
                            channel="in_app",
                            grievance_id=g.id,
                            sent_at=now_cmp,
                            idempotency_key=idem_key,
                        )
                        await write_audit(
                            session,
                            actor_type="SYSTEM",
                            actor_id="reminder_scheduler",
                            action="reminder:send",
                            entity_type="grievance",
                            entity_id=str(g.id),
                            after_state={"reminder_type": "silent_confirmation"},
                        )
                        reminded += 1
                except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
                    if not hasattr(session, "begin_nested"):
                        await session.rollback()
                    if isinstance(exc, IntegrityError):
                        skipped += 1
                    else:
                        failed += 1
                        error_messages.append(f"{g.id}: {type(exc).__name__}")
                        logger.warning(
                            "Reminder failure for grievance %s: %s",
                            g.id,
                            type(exc).__name__,
                        )

            completed_at = await async_now()
            run_status = "PARTIAL_FAILURE" if failed > 0 else "COMPLETED"
            job_run = await _record_job_run(
                session,
                job_type="citizen_reminders",
                execution_key=exec_key,
                status=run_status,
                attempt_count=1,
                scanned=scanned,
                processed=reminded,
                skipped=skipped,
                failed=failed,
                started_at=started_at,
                completed_at=completed_at,
                error_summary="; ".join(error_messages[:5]) if error_messages else None,
                details={"reminded": reminded},
            )
            job_run_id = str(job_run.id)
            await session.commit()

            return {
                "job_run_id": job_run_id,
                "execution_key": exec_key,
                "status": run_status,
                "scanned": scanned,
                "reminded": reminded,
                "skipped": skipped,
                "failed": failed,
            }

    if db is not None:
        return await _execute_with_session(db)

    async for session in get_db_session():
        return await _execute_with_session(session)

    raise RuntimeError("database session unavailable for citizen reminders")


async def run_sla_scan_with_retry(**kwargs: Any) -> dict[str, Any]:
    """Execute run_sla_scan wrapped with bounded transient-error retries."""
    res, attempts = await run_with_retry(
        lambda: run_sla_scan(**kwargs),
        job_name="sla_scan",
    )
    res["attempts"] = attempts
    return res


async def run_citizen_reminders_with_retry(**kwargs: Any) -> dict[str, Any]:
    """Execute run_citizen_reminders wrapped with bounded transient-error retries."""
    res, attempts = await run_with_retry(
        lambda: run_citizen_reminders(**kwargs),
        job_name="citizen_reminders",
    )
    res["attempts"] = attempts
    return res
