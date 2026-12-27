from __future__ import annotations

from datetime import date
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db, get_pipeline_client_dep, get_session_factory_dep
from app.core.config import Settings, get_settings
from app.core.time import business_today, default_business_date, ensure_utc
from app.models import SyncRun
from app.pipelines.runner import CONNECTORS, run_pipeline
from app.schemas.api import SyncRunAccepted, SyncRunResponse
from app.services.locks import PIPELINE_LOCK_NAME, acquire_lock, release_lock

router = APIRouter(tags=["sync-runs"])


def _sync_run_response(row: SyncRun) -> SyncRunResponse:
    return SyncRunResponse(
        id=row.id,
        run_group_id=row.run_group_id,
        provider=row.provider,
        business_date=row.business_date,
        trigger=row.trigger,
        status=row.status,
        started_at=ensure_utc(row.started_at),
        finished_at=ensure_utc(row.finished_at) if row.finished_at else None,
        duration_ms=row.duration_ms,
        records_fetched=row.records_fetched,
        records_upserted=row.records_upserted,
        pages_fetched=row.pages_fetched,
        attempts=row.attempts,
        error_message=row.error_message,
    )


@router.get("/sync-runs", response_model=list[SyncRunResponse])
def list_sync_runs(
    business_date: date | None = Query(default=None),
    provider: str | None = Query(default=None),
    status: str | None = Query(default=None),
    run_group_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[SyncRunResponse]:
    stmt = select(SyncRun).order_by(SyncRun.id.desc())
    if business_date is not None:
        stmt = stmt.where(SyncRun.business_date == business_date)
    if provider is not None:
        stmt = stmt.where(SyncRun.provider == provider)
    if status is not None:
        stmt = stmt.where(SyncRun.status == status)
    if run_group_id is not None:
        stmt = stmt.where(SyncRun.run_group_id == run_group_id)
    rows = db.scalars(stmt.limit(limit)).all()
    return [_sync_run_response(row) for row in rows]


def _execute_background_pipeline(
    engine,
    run_group_id: str,
    business_date: date,
    settings,
    session_factory: sessionmaker[Session],
    pipeline_client: httpx.Client | None,
) -> None:
    """Run the accepted sync in-process and release its pre-acquired lock once."""
    try:
        with session_factory() as session:
            run_pipeline(
                session,
                business_date,
                trigger="manual",
                settings=settings,
                client=pipeline_client,
                demo_date=business_today(settings),
                run_group_id=run_group_id,
                lock_owned=True,
            )
    finally:
        release_lock(engine, PIPELINE_LOCK_NAME, run_group_id)


@router.post("/sync-runs", response_model=SyncRunAccepted, status_code=202)
def create_sync_run(
    background_tasks: BackgroundTasks,
    business_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    session_factory: sessionmaker[Session] = Depends(get_session_factory_dep),
    pipeline_client: httpx.Client | None = Depends(get_pipeline_client_dep),
) -> SyncRunAccepted:
    target_date = business_date or default_business_date(settings)
    run_group_id = str(uuid4())
    bind = db.get_bind()
    if not acquire_lock(bind, PIPELINE_LOCK_NAME, run_group_id, settings.pipeline_lock_ttl_seconds):
        raise HTTPException(
            status_code=409, detail="another pipeline run is already in progress"
        )
    background_tasks.add_task(
        _execute_background_pipeline,
        bind,
        run_group_id,
        target_date,
        settings,
        session_factory,
        pipeline_client,
    )
    return SyncRunAccepted(
        run_group_id=run_group_id, business_date=target_date, providers=list(CONNECTORS)
    )
