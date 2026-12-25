from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.time import now_utc
from app.models import PipelineLock

PIPELINE_LOCK_NAME = "pipeline"

_INSERT_LOCK = text(
    "INSERT INTO pipeline_locks (name, owner, acquired_at, expires_at) "
    "VALUES (:name, :owner, :acquired_at, :expires_at) "
    "ON CONFLICT (name) DO NOTHING"
)


def acquire_lock(bind: Engine, name: str, owner: str, ttl_seconds: int) -> bool:
    now = now_utc()
    expires_at = now + timedelta(seconds=ttl_seconds)
    with Session(bind=bind) as session:
        session.execute(
            delete(PipelineLock).where(PipelineLock.name == name, PipelineLock.expires_at <= now)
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


def release_lock(bind: Engine, name: str, owner: str) -> None:
    with Session(bind=bind) as session:
        session.execute(
            delete(PipelineLock).where(PipelineLock.name == name, PipelineLock.owner == owner)
        )
        session.commit()
