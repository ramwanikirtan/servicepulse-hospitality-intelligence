from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class OverviewMetrics(BaseModel):
    net_revenue: Decimal | None
    gross_sales: Decimal | None
    discounts: Decimal | None
    refunds: Decimal | None
    guest_covers: int | None
    completed_orders: int | None
    avg_spend_per_guest: Decimal | None
    avg_order_value: Decimal | None
    no_show_rate: float | None = Field(
        description="No-shows divided by eligible (seated or no-show) reservations, in percent."
    )
    no_shows: int | None
    eligible_reservations: int | None
    revenue_growth_pct: float | None = Field(
        description="Net revenue change versus the same weekday last week, in percent."
    )
    prior_week_net_revenue: Decimal | None


class TrendPoint(BaseModel):
    business_date: date
    net_revenue: Decimal | None
    guest_covers: int | None


class LocationComparison(BaseModel):
    location: str
    name: str
    capacity: int
    net_revenue: Decimal | None
    guest_covers: int | None
    avg_spend_per_guest: Decimal | None
    no_show_rate: float | None
    no_shows: int | None
    eligible_reservations: int | None
    revenue_growth_pct: float | None


class ExpectedCovers(BaseModel):
    business_date: date
    total: int
    by_service: dict[str, int]


class Freshness(BaseModel):
    business_date: date
    required_sources: list[str]
    successful_sources: list[str]
    missing_sources: list[str]
    is_stale: bool


class OverviewResponse(BaseModel):
    demo_date: date
    business_date: date
    location: str | None
    currency: str
    has_data: bool
    metrics: OverviewMetrics
    expected_covers_today: ExpectedCovers
    revenue_trend: list[TrendPoint]
    location_comparison: list[LocationComparison]
    freshness: Freshness
    latest_successful_sync: datetime | None
    report_status: str | None
    warnings: list[str]


class LocationResponse(BaseModel):
    slug: str
    name: str
    capacity: int
    timezone: str


class HealthResponse(BaseModel):
    status: str
    database: str
    demo_date: date
