from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SyncRun


def latest_sync_statuses(session: Session, business_date: date) -> dict[str, str]:
    """Latest finished outcome per provider; an in-progress run is not an outcome yet."""
    rows = session.execute(
        select(SyncRun.provider, SyncRun.status)
        .where(SyncRun.business_date == business_date, SyncRun.status != "running")
        .order_by(SyncRun.id)
    ).all()
    latest: dict[str, str] = {}
    for provider, status in rows:
        latest[provider] = status
    return latest


def sync_freshness(
    session: Session, business_date: date, required_sources: list[str]
) -> tuple[list[str], list[str]]:
    latest = latest_sync_statuses(session, business_date)
    successful = sorted(provider for provider, status in latest.items() if status == "success")
    missing = [source for source in required_sources if source not in successful]
    return successful, missing


def dates_with_all_sources(
    session: Session, date_from: date, date_to: date, sources: list[str]
) -> set[date]:
    """Dates on which every given source has synced successfully at least once."""
    rows = session.execute(
        select(SyncRun.business_date, SyncRun.provider)
        .where(
            SyncRun.business_date.between(date_from, date_to),
            SyncRun.provider.in_(sources),
            SyncRun.status == "success",
        )
        .distinct()
    ).all()
    synced: dict[date, set[str]] = {}
    for business_date, provider in rows:
        synced.setdefault(business_date, set()).add(provider)
    return {day for day, providers in synced.items() if providers == set(sources)}
