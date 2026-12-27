from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.connectors import (
    BaseConnector,
    GoogleAdsConnector,
    OpenTableConnector,
    ToastConnector,
)
from app.core.config import Settings, get_settings
from app.core.time import business_today, now_utc
from app.models import SyncRun
from app.pipelines.upsert import (
    get_location_map,
    upsert_ads,
    upsert_orders,
    upsert_reservations,
)
from app.services.alerts import evaluate_alerts_for_date
from app.services.locks import PIPELINE_LOCK_NAME, acquire_lock, release_lock
from app.services.reports import refresh_daily_report


class PipelineBusyError(RuntimeError):
    pass


@dataclass(frozen=True)
class PipelineResult:
    business_date: date
    run_group_id: str
    provider_statuses: dict[str, str]
    missing_sources: list[str]
    report_status: str
    alerts_evaluated: int
    duration_ms: int


def build_connectors(client: httpx.Client, settings: Settings) -> dict[str, BaseConnector]:
    return {
        "toast": ToastConnector(client, settings.mock_base_url, settings),
        "opentable": OpenTableConnector(client, settings.mock_base_url, settings),
        "google_ads": GoogleAdsConnector(client, settings.mock_base_url, settings),
    }


UPSERTERS = {
    "orders": upsert_orders,
    "reservations": upsert_reservations,
    "ads": upsert_ads,
}


def run_pipeline(
    session: Session,
    business_date: date,
    *,
    trigger: str = "manual",
    settings: Settings | None = None,
    client: httpx.Client | None = None,
    demo_date: date | None = None,
    providers: Sequence[str] | None = None,
    run_group_id: str | None = None,
    lock_owned: bool = False,
) -> PipelineResult:
    """Run one pipeline date.

    When ``lock_owned`` is true, the caller has already acquired the pipeline
    lock and is responsible for releasing it; otherwise this function acquires
    and releases the lock itself.
    """
    settings = settings or get_settings()
    demo_date = demo_date or business_today(settings)
    run_group_id = run_group_id or str(uuid4())
    bind = session.get_bind()
    acquired = False
    if not lock_owned:
        acquired = acquire_lock(
            bind, PIPELINE_LOCK_NAME, run_group_id, settings.pipeline_lock_ttl_seconds
        )
        if not acquired:
            raise PipelineBusyError("another pipeline run is already in progress")

    pipeline_started = now_utc()
    owns_client = client is None
    http_client = client or httpx.Client(timeout=settings.http_timeout_seconds)
    statuses: dict[str, str] = {}
    try:
        all_connectors = build_connectors(http_client, settings)
        if providers is None:
            connectors = all_connectors
        else:
            requested = list(dict.fromkeys(providers))
            unknown = [provider for provider in requested if provider not in all_connectors]
            if not requested or unknown:
                detail = ", ".join(unknown) if unknown else "none requested"
                raise ValueError(f"unknown or empty provider selection: {detail}")
            connectors = {provider: all_connectors[provider] for provider in requested}
        location_map = get_location_map(session)
        for provider, connector in connectors.items():
            started = now_utc()
            run = SyncRun(
                run_group_id=run_group_id,
                provider=provider,
                business_date=business_date,
                trigger=trigger,
                status="running",
                started_at=started,
            )
            session.add(run)
            try:
                fetch_result = connector.fetch(
                    business_date, include_future=(business_date == demo_date)
                )
                upserter = UPSERTERS[connector.dataset]
                upserted = upserter(session, fetch_result.records, location_map)
                finished = now_utc()
                run.status = "success"
                run.finished_at = finished
                run.duration_ms = max(0, int((finished - started).total_seconds() * 1000))
                run.records_fetched = len(fetch_result.records)
                run.records_upserted = upserted
                run.pages_fetched = fetch_result.pages_fetched
                run.attempts = fetch_result.attempts
                session.commit()
                statuses[provider] = "success"
            except Exception as exc:  # one provider must not stop the others
                session.rollback()
                finished = now_utc()
                session.add(
                    SyncRun(
                        run_group_id=run_group_id,
                        provider=provider,
                        business_date=business_date,
                        trigger=trigger,
                        status="failed",
                        started_at=started,
                        finished_at=finished,
                        duration_ms=max(0, int((finished - started).total_seconds() * 1000)),
                        records_fetched=0,
                        records_upserted=0,
                        pages_fetched=0,
                        attempts=int(getattr(exc, "attempts", 0) or 0),
                        error_message=str(exc)[:2000],
                    )
                )
                session.commit()
                statuses[provider] = "failed"

        alerts_evaluated = evaluate_alerts_for_date(session, business_date)
        report = refresh_daily_report(session, business_date, demo_date, settings)
        missing_sources = list(report.missing_sources)
        report_status = report.status
        session.commit()
        finished_all = now_utc()
        return PipelineResult(
            business_date=business_date,
            run_group_id=run_group_id,
            provider_statuses=statuses,
            missing_sources=missing_sources,
            report_status=report_status,
            alerts_evaluated=alerts_evaluated,
            duration_ms=max(0, int((finished_all - pipeline_started).total_seconds() * 1000)),
        )
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_client:
            http_client.close()
        session.rollback()
        if acquired:
            release_lock(bind, PIPELINE_LOCK_NAME, run_group_id)
