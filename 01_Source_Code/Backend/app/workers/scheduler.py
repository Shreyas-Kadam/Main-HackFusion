"""Background scheduler lifecycle manager (Phase 6)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

from app.config.settings import get_settings
from app.workers.sla_scheduler import (
    run_citizen_reminders_with_retry,
    run_sla_scan_with_retry,
)

logger = logging.getLogger(__name__)


class BackgroundScheduler:
    """Singleton-safe asyncio scheduler wired into FastAPI lifespan."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._stop_event: asyncio.Event | None = None
        self._started = False

    @property
    def is_running(self) -> bool:
        return self._started and any(not t.done() for t in self._tasks.values())

    @property
    def active_jobs(self) -> list[str]:
        return [name for name, task in self._tasks.items() if not task.done()]

    async def _loop(
        self,
        *,
        name: str,
        interval_seconds: int,
        job_fn: Callable[[], Awaitable[dict]],
    ) -> None:
        assert self._stop_event is not None
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=interval_seconds,
                )
                break
            except TimeoutError:
                pass

            try:
                await job_fn()
            except Exception as exc:  # noqa: BLE001
                logger.error("Scheduled job %s failed: %s", name, type(exc).__name__)

    def start(self) -> bool:
        """Start configured background jobs if scheduler_enabled=True.

        Returns True if started, False if disabled or already running.
        """
        settings = get_settings()
        if not settings.scheduler_enabled:
            logger.info("Background scheduler disabled (SCHEDULER_ENABLED=false)")
            return False

        if self._started:
            logger.debug("Background scheduler already started; skipping duplicate start")
            return False

        if not settings.scheduler_sla_scan_enabled and not settings.scheduler_reminders_enabled:
            logger.info("Background scheduler has no enabled job types")
            return False

        self._stop_event = asyncio.Event()
        self._started = True

        if settings.scheduler_sla_scan_enabled:
            self._tasks["sla_scan"] = asyncio.create_task(
                self._loop(
                    name="sla_scan",
                    interval_seconds=settings.scheduler_sla_scan_interval_seconds,
                    job_fn=run_sla_scan_with_retry,
                ),
                name="hackfusion-sla-scan",
            )

        if settings.scheduler_reminders_enabled:
            self._tasks["citizen_reminders"] = asyncio.create_task(
                self._loop(
                    name="citizen_reminders",
                    interval_seconds=settings.scheduler_reminder_interval_seconds,
                    job_fn=run_citizen_reminders_with_retry,
                ),
                name="hackfusion-citizen-reminders",
            )

        logger.info("Background scheduler started with jobs: %s", list(self._tasks.keys()))
        return True

    async def stop(self) -> None:
        """Gracefully cancel and await all scheduled tasks."""
        if not self._started:
            return
        if self._stop_event is not None:
            self._stop_event.set()
        tasks = list(self._tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()
        self._stop_event = None
        self._started = False


_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler:
    """Return the singleton BackgroundScheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler()
    return _scheduler
