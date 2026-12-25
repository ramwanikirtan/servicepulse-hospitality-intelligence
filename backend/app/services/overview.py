from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.time import ensure_utc
from app.models import DailyReport, Location, SyncRun
from app.schemas.api import (
    ExpectedCovers,
    Freshness,
    LocationComparison,
    OverviewMetrics,
    OverviewResponse,
    TrendPoint,
)
from app.services.metrics import (
    ads_for_date,
    expected_covers_for_date,
    growth_pct,
    reservation_summary_for_date,
    sales_for_date,
)


class UnknownLocationError(ValueError):
    pass


def _freshness(session: Session, business_date: date, required_sources: list[str]) -> Freshness:
    rows = session.execute(
        select(SyncRun.provider)
        .where(SyncRun.business_date == business_date, SyncRun.status == "success")
        .distinct()
    ).all()
    successful = sorted({row[0] for row in rows})
    missing = [source for source in required_sources if source not in successful]
    return Freshness(
        business_date=business_date,
        required_sources=required_sources,
        successful_sources=successful,
        missing_sources=missing,
        is_stale=bool(missing),
    )


def build_overview(
    session: Session,
    business_date: date,
    *,
    location_slug: str | None = None,
    settings: Settings | None = None,
    demo_date: date | None = None,
) -> OverviewResponse:
    settings = settings or get_settings()
    demo_date = demo_date or settings.demo_date

    locations = list(session.scalars(select(Location).order_by(Location.id)))
    selected_location: Location | None = None
    if location_slug is not None:
        selected_location = next((loc for loc in locations if loc.slug == location_slug), None)
        if selected_location is None:
            raise UnknownLocationError(location_slug)
        locations = [selected_location]
    location_id = selected_location.id if selected_location is not None else None

    sales = sales_for_date(session, business_date, location_id)
    prior_date = business_date - timedelta(days=7)
    prior_sales = sales_for_date(session, prior_date, location_id)
    growth = growth_pct(sales.net_revenue_or_none, prior_sales.net_revenue_or_none)
    reservation_summary = reservation_summary_for_date(session, business_date, location_id)
    expected_today = expected_covers_for_date(session, demo_date, location_id)

    has_reservations = reservation_summary.total > 0
    metrics = OverviewMetrics(
        net_revenue=sales.net_revenue_or_none,
        gross_sales=sales.gross_sales if sales.has_orders else None,
        discounts=sales.discounts if sales.has_orders else None,
        refunds=sales.refunds if sales.has_orders else None,
        guest_covers=sales.covers if sales.has_orders else None,
        completed_orders=sales.order_count if sales.has_orders else None,
        avg_spend_per_guest=sales.avg_spend_per_guest,
        avg_order_value=sales.avg_order_value,
        no_show_rate=reservation_summary.no_show_rate_pct,
        no_shows=reservation_summary.no_shows if has_reservations else None,
        eligible_reservations=(reservation_summary.eligible if has_reservations else None),
        revenue_growth_pct=growth,
        prior_week_net_revenue=(prior_sales.net_revenue if prior_sales.has_orders else None),
    )

    trend: list[TrendPoint] = []
    for offset in range(13, -1, -1):
        day = business_date - timedelta(days=offset)
        day_sales = sales_for_date(session, day, location_id)
        trend.append(
            TrendPoint(
                business_date=day,
                net_revenue=day_sales.net_revenue_or_none,
                guest_covers=day_sales.covers if day_sales.has_orders else None,
            )
        )

    comparison: list[LocationComparison] = []
    for location in locations:
        loc_sales = sales_for_date(session, business_date, location.id)
        loc_prior = sales_for_date(session, prior_date, location.id)
        loc_reservations = reservation_summary_for_date(session, business_date, location.id)
        loc_has_reservations = loc_reservations.total > 0
        comparison.append(
            LocationComparison(
                location=location.slug,
                name=location.name,
                capacity=location.capacity,
                net_revenue=loc_sales.net_revenue_or_none,
                guest_covers=loc_sales.covers if loc_sales.has_orders else None,
                avg_spend_per_guest=loc_sales.avg_spend_per_guest,
                no_show_rate=loc_reservations.no_show_rate_pct,
                no_shows=loc_reservations.no_shows if loc_has_reservations else None,
                eligible_reservations=(loc_reservations.eligible if loc_has_reservations else None),
                revenue_growth_pct=growth_pct(
                    loc_sales.net_revenue_or_none, loc_prior.net_revenue_or_none
                ),
            )
        )

    freshness = _freshness(session, business_date, settings.required_source_list)
    warnings = [
        f"{source} has no successful sync for {business_date.isoformat()}; "
        f"figures may be incomplete."
        for source in freshness.missing_sources
    ]

    latest_sync = session.scalar(
        select(func.max(SyncRun.finished_at)).where(SyncRun.status == "success")
    )
    if latest_sync is not None:
        latest_sync = ensure_utc(latest_sync)

    report = session.scalar(select(DailyReport).where(DailyReport.business_date == business_date))

    ads = ads_for_date(session, business_date, location_id)
    has_data = bool(sales.has_orders or has_reservations or expected_today.total > 0 or ads.has_ads)

    return OverviewResponse(
        demo_date=demo_date,
        business_date=business_date,
        location=location_slug,
        currency="GBP",
        has_data=has_data,
        metrics=metrics,
        expected_covers_today=ExpectedCovers(
            business_date=demo_date,
            total=expected_today.total,
            by_service=expected_today.by_service,
        ),
        revenue_trend=trend,
        location_comparison=comparison,
        freshness=freshness,
        latest_successful_sync=latest_sync,
        report_status=report.status if report is not None else None,
        warnings=warnings,
    )
