"""Compare what each provider reports with what the database holds. Read-only."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.errors import ConnectorError
from app.core.config import Settings
from app.models import AdPerformance, Expense, Order, Reservation, SyncRun
from app.pipelines.runner import build_connectors
from app.services.metrics import to_decimal

# Dataset -> (table, column to add up, matching field on the normalized record).
DATASETS = {
    "orders": (Order, Order.gross_sales, "gross_sales"),
    "reservations": (Reservation, Reservation.party_size, "party_size"),
    "ads": (AdPerformance, AdPerformance.spend, "spend"),
    "expenses": (Expense, Expense.amount, "amount"),
}


@dataclass(frozen=True)
class ReconciliationIssue:
    business_date: date
    provider: str
    problem: str


def reconcile(
    session: Session, date_from: date, date_to: date, settings: Settings, client: httpx.Client
) -> list[ReconciliationIssue]:
    """List every date/provider that was never synced or differs from its source."""
    synced = set(
        session.execute(
            select(SyncRun.business_date, SyncRun.provider).where(
                SyncRun.business_date.between(date_from, date_to), SyncRun.status == "success"
            )
        ).tuples()
    )
    connectors = build_connectors(client, settings)
    issues: list[ReconciliationIssue] = []
    for offset in range((date_to - date_from).days + 1):
        day = date_from + timedelta(days=offset)
        for provider, connector in connectors.items():
            problem = (
                _difference(session, connector, day)
                if (day, provider) in synced
                else "no successful sync"
            )
            if problem:
                issues.append(ReconciliationIssue(day, provider, problem))
    return issues


def _difference(session: Session, connector, day: date) -> str | None:
    table, column, field = DATASETS[connector.dataset]
    try:
        records = connector.fetch(day).records
    except ConnectorError as exc:
        return f"source could not be read: {exc}"
    stored_count, stored_total = session.execute(
        select(func.count(table.id), func.sum(column)).where(
            table.provider == connector.provider, table.business_date == day
        )
    ).one()
    if stored_count != len(records):
        return f"source has {len(records)} records, database has {stored_count}"
    source_total = sum((to_decimal(getattr(row, field)) for row in records), Decimal("0"))
    # SQLite adds decimals as floats, so round both totals to pence.
    stored = to_decimal(stored_total).quantize(Decimal("0.01"))
    if stored != source_total.quantize(Decimal("0.01")):
        return f"source {field} total is {source_total}, database total is {stored}"
    return None
