from __future__ import annotations

from datetime import date

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.time import business_today
from app.models import SyncRun
from app.pipelines.runner import PipelineResult, run_pipeline


def find_unresolved_failures(session: Session) -> dict[date, list[str]]:
    """Return provider/date pairs whose latest sync outcome is a failure."""
    failed_runs = session.execute(
        select(SyncRun.id, SyncRun.provider, SyncRun.business_date)
        .where(SyncRun.status == "failed")
        .order_by(SyncRun.id)
    ).all()
    unresolved: dict[date, set[str]] = {}
    for run_id, provider, business_date in failed_runs:
        healed = session.scalar(
            select(SyncRun.id)
            .where(
                SyncRun.provider == provider,
                SyncRun.business_date == business_date,
                SyncRun.status == "success",
                SyncRun.id > run_id,
            )
            .limit(1)
        )
        if healed is None:
            unresolved.setdefault(business_date, set()).add(provider)
    return {day: sorted(providers) for day, providers in sorted(unresolved.items())}


def replay_unresolved_failures(
    session: Session,
    *,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
    demo_date: date | None = None,
) -> list[PipelineResult]:
    settings = settings or get_settings()
    effective_demo_date = demo_date or business_today(settings)
    targets = find_unresolved_failures(session)
    results: list[PipelineResult] = []
    for business_date, providers in targets.items():
        results.append(
            run_pipeline(
                session,
                business_date,
                trigger="replay",
                settings=settings,
                client=client,
                demo_date=effective_demo_date,
                providers=providers,
            )
        )
    return results
