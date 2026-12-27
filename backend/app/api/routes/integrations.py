from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.routes.sync_runs import _sync_run_response
from app.core.config import Settings, get_settings
from app.core.constants import PROVIDER_LABELS
from app.core.time import default_business_date, ensure_utc
from app.models import DailyReport, SyncRun
from app.schemas.api import IntegrationResponse, ProviderIntegration
from app.services.freshness import sync_freshness

router = APIRouter(tags=["integrations"])


@router.get("/integrations", response_model=IntegrationResponse)
def get_integrations(
    business_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IntegrationResponse:
    target_date = business_date or default_business_date(settings)
    runs = db.scalars(select(SyncRun).order_by(SyncRun.id)).all()

    latest_by_provider: dict[str, SyncRun] = {}
    last_success_by_provider: dict[str, SyncRun] = {}
    for run in runs:
        latest_by_provider[run.provider] = run
        if run.status == "success":
            last_success_by_provider[run.provider] = run

    required_sources = settings.required_source_list
    successful_sources, missing_sources = sync_freshness(
        db, target_date, required_sources
    )

    provider_names = list(
        dict.fromkeys(required_sources + sorted(latest_by_provider.keys()))
    )
    providers: list[ProviderIntegration] = []
    for provider in provider_names:
        latest = latest_by_provider.get(provider)
        last_success = last_success_by_provider.get(provider)
        providers.append(
            ProviderIntegration(
                provider=provider,
                required=provider in required_sources,
                latest_status=latest.status if latest else None,
                latest_run=_sync_run_response(latest) if latest else None,
                last_success_at=ensure_utc(last_success.finished_at)
                if last_success and last_success.finished_at
                else None,
                last_success_business_date=last_success.business_date
                if last_success
                else None,
                records_fetched=latest.records_fetched if latest else 0,
                records_upserted=latest.records_upserted if latest else 0,
                pages_fetched=latest.pages_fetched if latest else 0,
                attempts=latest.attempts if latest else 0,
                error_message=latest.error_message if latest else None,
                data_warning=(
                    f"{PROVIDER_LABELS.get(provider, provider)} has no successful sync for "
                    f"{target_date.isoformat()}"
                    if provider in missing_sources
                    else None
                ),
            )
        )

    latest_success = db.scalar(
        select(func.max(SyncRun.finished_at)).where(SyncRun.status == "success")
    )
    report = db.scalar(
        select(DailyReport).where(DailyReport.business_date == target_date)
    )
    return IntegrationResponse(
        business_date=target_date,
        required_sources=list(required_sources),
        successful_sources=list(successful_sources),
        missing_sources=list(missing_sources),
        report_status=report.status if report is not None else None,
        latest_successful_sync=ensure_utc(latest_success) if latest_success else None,
        providers=providers,
    )
