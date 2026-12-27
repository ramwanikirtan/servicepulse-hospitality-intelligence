from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import LOCATION_CAPACITY, PROVIDER_LABELS
from app.models import Alert, Location, SyncRun
from app.services.metrics import (
    ads_for_date,
    expected_covers_for_date,
    growth_pct,
    reservation_summary_for_date,
    sales_for_date,
)

REVENUE_DECLINE_THRESHOLD_PCT = Decimal("-15.0")
NO_SHOW_THRESHOLD_PCT = Decimal("5.0")
ROAS_THRESHOLD = Decimal("2.0")


@dataclass(frozen=True)
class AlertCandidate:
    rule_key: str
    scope_key: str
    location_id: int | None
    severity: str
    metric: str
    observed_value: Decimal | None
    threshold: Decimal | None
    unit: str | None
    explanation: str


def build_alert_candidates(session: Session, business_date: date) -> list[AlertCandidate]:
    candidates: list[AlertCandidate] = []
    locations = list(session.scalars(select(Location).order_by(Location.id)))
    prior_date = business_date - timedelta(days=7)

    for location in locations:
        capacity = LOCATION_CAPACITY.get(location.slug, location.capacity)

        current_sales = sales_for_date(session, business_date, location.id)
        prior_sales = sales_for_date(session, prior_date, location.id)
        growth = growth_pct(current_sales.net_revenue_or_none, prior_sales.net_revenue_or_none)
        if growth is not None and Decimal(str(growth)) < REVENUE_DECLINE_THRESHOLD_PCT:
            candidates.append(
                AlertCandidate(
                    rule_key="revenue_decline",
                    scope_key=location.slug,
                    location_id=location.id,
                    severity="critical",
                    metric="revenue_growth_pct",
                    observed_value=Decimal(str(growth)),
                    threshold=REVENUE_DECLINE_THRESHOLD_PCT,
                    unit="%",
                    explanation=(
                        f"{location.name} net revenue is {abs(growth):.1f}% below the "
                        f"same weekday last week ({prior_date.isoformat()})."
                    ),
                )
            )

        reservation_summary = reservation_summary_for_date(session, business_date, location.id)
        no_show_rate = reservation_summary.no_show_rate_pct
        if no_show_rate is not None and Decimal(str(no_show_rate)) > NO_SHOW_THRESHOLD_PCT:
            candidates.append(
                AlertCandidate(
                    rule_key="high_no_show_rate",
                    scope_key=location.slug,
                    location_id=location.id,
                    severity="warning",
                    metric="no_show_rate",
                    observed_value=Decimal(str(no_show_rate)),
                    threshold=NO_SHOW_THRESHOLD_PCT,
                    unit="%",
                    explanation=(
                        f"{location.name} no-show rate is {no_show_rate:.1f}% "
                        f"({reservation_summary.no_shows} of "
                        f"{reservation_summary.eligible} eligible reservations), "
                        f"above the 5% threshold."
                    ),
                )
            )

        covers = expected_covers_for_date(session, business_date, location.id)
        for service in ("lunch", "dinner"):
            service_covers = covers.by_service.get(service, 0)
            if service_covers > capacity:
                candidates.append(
                    AlertCandidate(
                        rule_key="reservation_pressure",
                        scope_key=location.slug,
                        location_id=location.id,
                        severity="warning",
                        metric="expected_covers",
                        observed_value=Decimal(service_covers),
                        threshold=Decimal(capacity),
                        unit="covers",
                        explanation=(
                            f"{location.name} {service} expected covers are "
                            f"{service_covers}, above capacity of {capacity}."
                        ),
                    )
                )
                break

        ads = ads_for_date(session, business_date, location.id)
        if ads.has_ads and ads.spend > 0 and ads.roas is not None and ads.roas < ROAS_THRESHOLD:
            candidates.append(
                AlertCandidate(
                    rule_key="marketing_inefficiency",
                    scope_key=location.slug,
                    location_id=location.id,
                    severity="warning",
                    metric="roas",
                    observed_value=ads.roas,
                    threshold=ROAS_THRESHOLD,
                    unit="x",
                    explanation=(
                        f"{location.name} ROAS is {float(ads.roas):.2f}x, below the "
                        f"2.0x threshold (spend GBP {ads.spend}, attributed revenue "
                        f"GBP {ads.attributed_revenue})."
                    ),
                )
            )

    failed_runs = list(
        session.scalars(
            select(SyncRun)
            .where(SyncRun.business_date == business_date, SyncRun.status == "failed")
            .order_by(SyncRun.id)
        )
    )
    seen_providers: set[str] = set()
    for run in failed_runs:
        if run.provider in seen_providers:
            continue
        seen_providers.add(run.provider)
        candidates.append(
            AlertCandidate(
                rule_key="integration_failure",
                scope_key=run.provider,
                location_id=None,
                severity="critical",
                metric="sync_status",
                observed_value=None,
                threshold=None,
                unit=None,
                explanation=(
                    f"{PROVIDER_LABELS.get(run.provider, run.provider)} sync failed for "
                    f"{business_date.isoformat()}: "
                    f"{run.error_message or 'unknown error'}"
                ),
            )
        )

    return candidates


def evaluate_alerts_for_date(session: Session, business_date: date) -> int:
    candidates = build_alert_candidates(session, business_date)
    for candidate in candidates:
        existing = session.scalar(
            select(Alert).where(
                Alert.rule_key == candidate.rule_key,
                Alert.scope_key == candidate.scope_key,
                Alert.business_date == business_date,
            )
        )
        if existing is None:
            existing = Alert(
                rule_key=candidate.rule_key,
                scope_key=candidate.scope_key,
                business_date=business_date,
            )
            session.add(existing)
        existing.location_id = candidate.location_id
        existing.severity = candidate.severity
        existing.metric = candidate.metric
        existing.observed_value = candidate.observed_value
        existing.threshold = candidate.threshold
        existing.unit = candidate.unit
        existing.explanation = candidate.explanation
        # acknowledged_at is deliberately never reset on rerun.
    session.flush()
    return len(candidates)
