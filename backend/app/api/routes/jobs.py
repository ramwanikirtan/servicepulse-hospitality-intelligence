from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.time import now_utc
from app.scheduler import next_run_at
from app.schemas.api import JobStatusResponse
from app.services.monitoring import latest_job, scheduler_health

router = APIRouter(tags=["jobs"])


@router.get("/jobs/status", response_model=JobStatusResponse)
def get_job_status(
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> JobStatusResponse:
    return JobStatusResponse(
        scheduler=scheduler_health(db, next_run_at(now_utc(), settings.timezone)),
        last_run=latest_job(db),
        last_success=latest_job(db, successful_only=True),
        last_scheduled_run=latest_job(db, trigger="schedule"),
    )
