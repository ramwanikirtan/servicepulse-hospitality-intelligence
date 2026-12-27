from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.time import ensure_utc, now_utc
from app.models import PipelineLock, SyncRun

PIPELINE_LOCK_NAME = "pipeline"
ABANDONED_RUN_ERROR = "Abandoned: pipeline lock expired before the run completed"

_INSERT_LOCK = text(
    "INSERT INTO pipeline_locks (name, owner, acquired_at, expires_at) "
    "VALUES (:name, :owner, :acquired_at, :expires_at) "
    "ON CONFLICT (name) DO NOTHING"
)


def acquire_lock(bind: Engine, name: str, owner: str, ttl_seconds: int) -> bool:
    now = now_utc()
    expires_at = now + timedelta(seconds=ttl_seconds)
    with Session(bind=bind) as session:
        expired = list(
            session.scalars(
                select(PipelineLock).where(
                    PipelineLock.name == name, PipelineLock.expires_at <= now
                )
            )
        )
        if expired and name == PIPELINE_LOCK_NAME:
            _mark_abandoned_runs(session, [lock.owner for lock in expired], now)
        session.execute(
            delete(PipelineLock)
            .where(PipelineLock.name == name, PipelineLock.expires_at <= now)
            .execution_options(synchronize_session=False)
        )
        result = session.execute(
            _INSERT_LOCK,
            {
                "name": name,
                "owner": owner,
                "acquired_at": now,
                "expires_at": expires_at,
            },
        )
        session.commit()
        return result.rowcount == 1


def _mark_abandoned_runs(session: Session, owners: list[str], finished_at: datetime) -> None:
    runs = list(
        session.scalars(
            select(SyncRun).where(
                SyncRun.run_group_id.in_(owners), SyncRun.status == "running"
            )
        )
    )
    for run in runs:
        run.status = "failed"
        run.finished_at = finished_at
        run.duration_ms = max(
            0, int((finished_at - ensure_utc(run.started_at)).total_seconds() * 1000)
        )
        run.error_message = ABANDONED_RUN_ERROR


def release_lock(bind: Engine, name: str, owner: str) -> None:
    with Session(bind=bind) as session:
        session.execute(
            delete(PipelineLock).where(PipelineLock.name == name, PipelineLock.owner == owner)
        )
        session.commit()
