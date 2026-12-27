from __future__ import annotations

import logging
import signal
import threading
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_session_factory
from app.core.time import business_today, ensure_utc, get_zone, now_utc
from app.pipelines.runner import PipelineBusyError, PipelineResult, run_pipeline
from app.services.monitoring import heartbeat

logger = logging.getLogger(__name__)

SCHEDULE_HOUR = 5
SCHEDULE_MINUTE = 0


def next_run_at(
    now: datetime,
    tz_name: str,
    *,
    hour: int = SCHEDULE_HOUR,
    minute: int = SCHEDULE_MINUTE,
) -> datetime:
    zone = get_zone(tz_name)
    local_now = ensure_utc(now).astimezone(zone)
    candidate_day = local_now.date()
    candidate = datetime.combine(candidate_day, time(hour, minute), tzinfo=zone)
    if candidate <= local_now:
        candidate_day += timedelta(days=1)
        candidate = datetime.combine(candidate_day, time(hour, minute), tzinfo=zone)
    return candidate.astimezone(UTC)


def run_scheduled_pipeline(
    settings: Settings | None = None,
    *,
    now: datetime | None = None,
    session_factory: sessionmaker[Session] | None = None,
    client: httpx.Client | None = None,
) -> PipelineResult:
    settings = settings or get_settings()
    moment = ensure_utc(now) if now is not None else now_utc()
    demo_date = business_today(settings, now=moment)
    business_date = demo_date - timedelta(days=1)
    factory = session_factory or get_session_factory()
    with factory() as session:
        return run_pipeline(
            session,
            business_date,
            trigger="schedule",
            settings=settings,
            client=client,
            demo_date=demo_date,
        )


def run_scheduler(
    settings: Settings | None = None,
    *,
    stop_event: threading.Event | None = None,
    current_time: Callable[[], datetime] = now_utc,
    runner: Callable[[Settings], PipelineResult] = run_scheduled_pipeline,
) -> None:
    settings = settings or get_settings()
    stop = stop_event or threading.Event()
    logger.info(
        "scheduler_started",
        extra={
            "timezone": settings.timezone,
            "schedule": f"{SCHEDULE_HOUR:02d}:{SCHEDULE_MINUTE:02d}",
        },
    )
    while not stop.is_set():
        now = ensure_utc(current_time())
        next_run = next_run_at(now, settings.timezone)
        wait_seconds = max(0.0, (next_run - now).total_seconds())
        logger.info(
            "scheduler_waiting",
            extra={"next_run": next_run, "wait_seconds": round(wait_seconds)},
        )
        if stop.wait(wait_seconds):
            break
        try:
            result = runner(settings)
        except PipelineBusyError:
            logger.warning(
                "scheduler_skipped_busy",
                extra={
                    "business_date": business_today(settings, now=next_run) - timedelta(days=1)
                },
            )
        except Exception:
            logger.exception("scheduler_run_failed")
        else:
            logger.info(
                "scheduler_run_complete",
                extra={
                    "run_id": result.run_group_id,
                    "business_date": result.business_date,
                    "report_status": result.report_status,
                    "providers": result.provider_statuses,
                },
            )
    logger.info("scheduler_stopped")


def run_scheduler_cli(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    stop_event = threading.Event()

    def request_stop(signum: int, _frame: object) -> None:
        logger.info("scheduler_stop_requested", extra={"signal": signum})
        stop_event.set()

    previous: dict[int, object] = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[sig] = signal.signal(sig, request_stop)
        except (ValueError, OSError):
            continue
    try:
        with heartbeat(get_session_factory()):
            run_scheduler(settings, stop_event=stop_event)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return 0
