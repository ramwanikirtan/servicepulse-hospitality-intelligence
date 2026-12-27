from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.constants import AD_PROVIDERS
from app.core.time import ensure_utc, get_zone
from app.models import Location, Reservation
from app.schemas.api import (
    CampaignMetric,
    HourlyMetric,
    LocationRevenueMetric,
    MarketingResponse,
    MarketingSummary,
    MarketingTrendPoint,
    ReservationResponse,
    ReservationServiceMetric,
    ReservationSourceMetric,
    ReservationStatusCount,
    ReservationSummaryResponse,
    ReservationTimeSlot,
    RevenueResponse,
    RevenueSummary,
    ServiceMetric,
    TrendPoint,
)
from app.services.freshness import dates_with_all_sources
from app.services.metrics import (
    SalesAggregate,
    ads_for_date,
    campaigns_for_date,
    hourly_sales_for_date,
    reservation_summary_for_date,
    sales_by_service_for_date,
    sales_for_date,
)

ZERO = Decimal("0.00")


def _location_map(session: Session) -> dict[int, Location]:
    return {row.id: row for row in session.scalars(select(Location).order_by(Location.id))}


def _sales_summary(sales: SalesAggregate) -> RevenueSummary:
    return RevenueSummary(
        gross_sales=sales.gross_sales if sales.has_orders else None,
        food_sales=sales.food_sales if sales.has_orders else None,
        beverage_sales=sales.beverage_sales if sales.has_orders else None,
        discounts=sales.discounts if sales.has_orders else None,
        refunds=sales.refunds if sales.has_orders else None,
        net_revenue=sales.net_revenue if sales.has_orders else None,
        covers=sales.covers if sales.has_orders else None,
        completed_orders=sales.order_count if sales.has_orders else None,
        avg_spend_per_guest=sales.avg_spend_per_guest,
        avg_order_value=sales.avg_order_value,
    )


def _service_metric(service: str, agg: SalesAggregate | None) -> ServiceMetric:
    if agg is None:
        return ServiceMetric(
            service=service,
            gross_sales=ZERO,
            food_sales=None,
            beverage_sales=None,
            discounts=ZERO,
            refunds=ZERO,
            net_revenue=ZERO,
            covers=0,
            orders=0,
            avg_spend_per_guest=None,
        )
    return ServiceMetric(
        service=service,
        gross_sales=agg.gross_sales,
        food_sales=agg.food_sales,
        beverage_sales=agg.beverage_sales,
        discounts=agg.discounts,
        refunds=agg.refunds,
        net_revenue=agg.net_revenue,
        covers=agg.covers,
        orders=agg.order_count,
        avg_spend_per_guest=agg.avg_spend_per_guest,
    )


def build_revenue_response(
    session: Session,
    business_date: date,
    location_id: int | None,
    settings: Settings | None = None,
) -> RevenueResponse:
    settings = settings or get_settings()
    sales = sales_for_date(session, business_date, location_id)

    service_groups = sales_by_service_for_date(session, business_date, location_id)
    service_split = [
        _service_metric("lunch", service_groups.get("lunch")),
        _service_metric("dinner", service_groups.get("dinner")),
    ]

    hourly_rows = hourly_sales_for_date(session, business_date, location_id, settings)
    hourly = [
        HourlyMetric(
            hour=int(row["hour"]),
            orders=int(row["orders"]),
            covers=row["covers"],
            gross_sales=row["gross_sales"],
            food_sales=row["food_sales"],
            beverage_sales=row["beverage_sales"],
            discounts=row["discounts"],
            refunds=row["refunds"],
            net_revenue=row["net_revenue"],
        )
        for row in hourly_rows
    ]

    locations = _location_map(session)
    location_slug = locations[location_id].slug if location_id is not None else None
    if location_id is not None:
        location_breakdown_locations = [locations[location_id]]
    else:
        location_breakdown_locations = list(locations.values())

    location_breakdown: list[LocationRevenueMetric] = []
    for location in location_breakdown_locations:
        loc_sales = sales_for_date(session, business_date, location.id)
        location_breakdown.append(
            LocationRevenueMetric(
                location=location.slug,
                name=location.name,
                capacity=location.capacity,
                gross_sales=loc_sales.gross_sales if loc_sales.has_orders else None,
                food_sales=loc_sales.food_sales if loc_sales.has_orders else None,
                beverage_sales=loc_sales.beverage_sales if loc_sales.has_orders else None,
                discounts=loc_sales.discounts if loc_sales.has_orders else None,
                refunds=loc_sales.refunds if loc_sales.has_orders else None,
                net_revenue=loc_sales.net_revenue if loc_sales.has_orders else None,
                covers=loc_sales.covers if loc_sales.has_orders else None,
                completed_orders=loc_sales.order_count if loc_sales.has_orders else None,
            )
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

    return RevenueResponse(
        business_date=business_date,
        location=location_slug,
        currency="GBP",
        has_data=sales.has_orders,
        summary=_sales_summary(sales),
        service_split=service_split,
        hourly=hourly,
        location_breakdown=location_breakdown,
        daily_trend=trend,
    )


def _reservation_local_slot(reserved_at: Any, settings: Settings) -> str:
    return ensure_utc(reserved_at).astimezone(get_zone(settings.timezone)).strftime("%H:%M")


def build_reservation_response(
    session: Session,
    business_date: date,
    location_id: int | None,
    settings: Settings | None = None,
) -> ReservationResponse:
    settings = settings or get_settings()
    locations = _location_map(session)
    summary = reservation_summary_for_date(session, business_date, location_id)

    stmt = select(Reservation).where(Reservation.business_date == business_date)
    if location_id is not None:
        stmt = stmt.where(Reservation.location_id == location_id)
    rows = list(session.scalars(stmt))

    status_groups: dict[str, dict[str, int]] = {}
    source_groups: dict[str, dict[str, int]] = {}
    slot_groups: dict[str, dict[str, int]] = {}
    total_covers = 0
    for reservation in rows:
        total_covers += int(reservation.party_size)
        status = reservation.status
        status_entry = status_groups.setdefault(
            status, {"reservations": 0, "covers": 0, "no_shows": 0}
        )
        status_entry["reservations"] += 1
        status_entry["covers"] += int(reservation.party_size)
        if status == "no_show":
            status_entry["no_shows"] += 1

        source = reservation.source
        source_entry = source_groups.setdefault(
            source, {"reservations": 0, "covers": 0, "no_shows": 0}
        )
        source_entry["reservations"] += 1
        source_entry["covers"] += int(reservation.party_size)
        if status == "no_show":
            source_entry["no_shows"] += 1

        slot = _reservation_local_slot(reservation.reserved_at, settings)
        slot_entry = slot_groups.setdefault(slot, {"reservations": 0, "covers": 0, "no_shows": 0})
        slot_entry["reservations"] += 1
        slot_entry["covers"] += int(reservation.party_size)
        if status == "no_show":
            slot_entry["no_shows"] += 1

    statuses = [
        ReservationStatusCount(
            status=status,
            reservations=values["reservations"],
            covers=values["covers"],
            no_shows=values["no_shows"],
        )
        for status, values in sorted(status_groups.items())
    ]
    services = []
    for service in ("lunch", "dinner"):
        service_rows = [r for r in rows if r.service == service]
        services.append(
            ReservationServiceMetric(
                service=service,
                reservations=len(service_rows),
                covers=sum(int(r.party_size) for r in service_rows),
                no_shows=sum(1 for r in service_rows if r.status == "no_show"),
            )
        )
    time_slots = [
        ReservationTimeSlot(
            time_slot=slot,
            reservations=values["reservations"],
            covers=values["covers"],
            no_shows=values["no_shows"],
        )
        for slot, values in sorted(slot_groups.items())
    ]
    sources = [
        ReservationSourceMetric(
            source=source,
            reservations=values["reservations"],
            covers=values["covers"],
            no_shows=values["no_shows"],
        )
        for source, values in sorted(source_groups.items())
    ]

    eligible = summary.eligible
    no_show_rate = None
    if eligible:
        no_show_rate = round((Decimal(summary.no_shows) / Decimal(eligible)) * Decimal(100), 2)
    cancellation_rate = None
    if summary.total:
        cancellation_rate = round(
            (Decimal(summary.cancelled) / Decimal(summary.total)) * Decimal(100), 2
        )

    return ReservationResponse(
        business_date=business_date,
        location=locations[location_id].slug if location_id is not None else None,
        currency="GBP",
        has_data=summary.total > 0,
        summary=ReservationSummaryResponse(
            total_reservations=summary.total,
            total_covers=total_covers,
            expected_covers=sum(r.party_size for r in rows if r.status != "cancelled"),
            eligible_reservations=eligible,
            no_shows=summary.no_shows,
            cancelled=summary.cancelled,
            no_show_rate=no_show_rate,
            cancellation_rate=cancellation_rate,
        ),
        statuses=statuses,
        services=services,
        time_slots=time_slots,
        sources=sources,
    )


def build_marketing_response(
    session: Session,
    business_date: date,
    location_id: int | None,
    settings: Settings | None = None,
) -> MarketingResponse:
    settings = settings or get_settings()
    ads = ads_for_date(session, business_date, location_id)
    locations = _location_map(session)
    campaign_rows = campaigns_for_date(session, business_date, location_id)

    campaigns: list[CampaignMetric] = []
    for row in campaign_rows:
        location = (
            locations.get(int(row["location_id"]))
            if row["location_id"] is not None
            else None
        )
        campaigns.append(
            CampaignMetric(
                provider=str(row["provider"]),
                campaign_id=str(row["campaign_id"]),
                campaign_name=str(row["campaign_name"]),
                location=location.slug if location else "",
                impressions=int(row["impressions"]),
                clicks=int(row["clicks"]),
                spend=row["spend"],
                attributed_revenue=row["attributed_revenue"],
                roas=row["roas"],
                cpc=row["cpc"],
            )
        )

    # One platform's spend alone would look like a real fall, so partial days are gaps.
    ad_sources = [source for source in settings.required_source_list if source in AD_PROVIDERS]
    complete_days = dates_with_all_sources(
        session, business_date - timedelta(days=13), business_date, ad_sources
    )
    trend: list[MarketingTrendPoint] = []
    for offset in range(13, -1, -1):
        day = business_date - timedelta(days=offset)
        day_ads = ads_for_date(session, day, location_id)
        known = day_ads.has_ads and day in complete_days
        trend.append(
            MarketingTrendPoint(
                business_date=day,
                spend=day_ads.spend if known else None,
                attributed_revenue=day_ads.attributed_revenue if known else None,
                roas=day_ads.roas if known else None,
            )
        )

    return MarketingResponse(
        business_date=business_date,
        location=locations[location_id].slug if location_id is not None else None,
        currency="GBP",
        has_data=ads.has_ads or len(campaigns) > 0,
        summary=MarketingSummary(
            spend=ads.spend,
            attributed_revenue=ads.attributed_revenue,
            roas=ads.roas,
            cpc=ads.cpc,
            impressions=ads.impressions,
            clicks=ads.clicks,
        ),
        campaigns=campaigns,
        daily_trend=trend,
    )
