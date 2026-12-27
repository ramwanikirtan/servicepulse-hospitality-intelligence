"""Is the nightly job alive, and when did it last run and last succeed?"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.time import ensure_utc, now_utc
from app.models import SchedulerHeartbeat, SyncRun
from app.schemas.api import JobRun, SchedulerHealth

logger = logging.getLogger(__name__)

SCHEDULER_NAME = "nightly"
HEARTBEAT_SECONDS = 60
# Three missed heartbeats mean the scheduler has stopped.
STALE_AFTER = timedelta(seconds=HEARTBEAT_SECONDS * 3)


def record_heartbeat(session: Session, started_at: datetime, seen_at: datetime) -> None:
    session.merge(
        SchedulerHeartbeat(name=SCHEDULER_NAME, started_at=started_at, last_seen_at=seen_at)
    )
    session.commit()


@contextmanager
def heartbeat(
    session_factory: sessionmaker[Session], interval_seconds: float = HEARTBEAT_SECONDS
) -> Iterator[None]:
    """Record a heartbeat from a background thread, including while a sync is running."""
    started_at = now_utc()
    stop = threading.Event()

    def beat() -> None:
        while True:
            try:
                with session_factory() as session:
                    record_heartbeat(session, started_at, now_utc())
            except Exception:
                # A brief database outage must not stop later heartbeats.
                logger.exception("scheduler_heartbeat_failed")
            if stop.wait(interval_seconds):
                return

    thread = threading.Thread(target=beat, name="scheduler-heartbeat", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=5)


def scheduler_health(
    session: Session, next_run_at: datetime, now: datetime | None = None
) -> SchedulerHealth:
    now = now or now_utc()
    row = session.get(SchedulerHeartbeat, SCHEDULER_NAME)
    if row is None:
        return SchedulerHealth(
            status="never_started", started_at=None, last_seen_at=None, next_run_at=None
        )
    last_seen = ensure_utc(row.last_seen_at)
    healthy = now - last_seen <= STALE_AFTER
    return SchedulerHealth(
        status="healthy" if healthy else "stale",
        started_at=ensure_utc(row.started_at),
        last_seen_at=last_seen,
        next_run_at=next_run_at if healthy else None,
    )


def latest_job(
    session: Session, *, successful_only: bool = False, trigger: str | None = None
) -> JobRun | None:
    """Summarize the newest pipeline run; one run has one sync_runs row per provider."""
    failed = func.sum(case((SyncRun.status == "failed", 1), else_=0))
    running = func.sum(case((SyncRun.status == "running", 1), else_=0))
    stmt = (
        select(
            SyncRun.run_group_id,
            SyncRun.trigger,
            SyncRun.business_date,
            func.min(SyncRun.started_at),
            func.max(SyncRun.finished_at),
            failed,
            running,
        )
        .group_by(SyncRun.run_group_id, SyncRun.trigger, SyncRun.business_date)
        .order_by(func.max(SyncRun.id).desc())
        .limit(1)
    )
    if trigger is not None:
        stmt = stmt.where(SyncRun.trigger == trigger)
    if successful_only:
        stmt = stmt.having(failed == 0, running == 0)
    row = session.execute(stmt).first()
    if row is None:
        return None
    run_group_id, run_trigger, business_date, started_at, finished_at, failures, unfinished = row
    return JobRun(
        run_group_id=run_group_id,
        trigger=run_trigger,
        business_date=business_date,
        status="running" if unfinished else "failed" if failures else "success",
        failed_providers=int(failures),
        started_at=ensure_utc(started_at),
        finished_at=ensure_utc(finished_at) if finished_at and not unfinished else None,
    )
