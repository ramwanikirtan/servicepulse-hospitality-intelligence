from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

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


class RevenueSummary(BaseModel):
    gross_sales: Decimal | None
    food_sales: Decimal | None
    beverage_sales: Decimal | None
    discounts: Decimal | None
    refunds: Decimal | None
    net_revenue: Decimal | None
    covers: int | None
    completed_orders: int | None
    avg_spend_per_guest: Decimal | None
    avg_order_value: Decimal | None


class ServiceMetric(BaseModel):
    service: str
    gross_sales: Decimal | None
    food_sales: Decimal | None
    beverage_sales: Decimal | None
    discounts: Decimal | None
    refunds: Decimal | None
    net_revenue: Decimal | None
    covers: int | None
    orders: int | None
    avg_spend_per_guest: Decimal | None


class HourlyMetric(BaseModel):
    hour: int
    orders: int
    covers: int | None
    gross_sales: Decimal | None
    food_sales: Decimal | None
    beverage_sales: Decimal | None
    discounts: Decimal | None
    refunds: Decimal | None
    net_revenue: Decimal | None


class LocationRevenueMetric(BaseModel):
    location: str
    name: str
    capacity: int
    gross_sales: Decimal | None
    food_sales: Decimal | None
    beverage_sales: Decimal | None
    discounts: Decimal | None
    refunds: Decimal | None
    net_revenue: Decimal | None
    covers: int | None
    completed_orders: int | None


class RevenueResponse(BaseModel):
    business_date: date
    location: str | None
    currency: str
    has_data: bool
    summary: RevenueSummary
    service_split: list[ServiceMetric]
    hourly: list[HourlyMetric]
    location_breakdown: list[LocationRevenueMetric]
    daily_trend: list[TrendPoint]


class ReservationStatusCount(BaseModel):
    status: str
    reservations: int
    covers: int
    no_shows: int


class ReservationServiceMetric(BaseModel):
    service: str
    reservations: int
    covers: int
    no_shows: int


class ReservationTimeSlot(BaseModel):
    time_slot: str
    reservations: int
    covers: int
    no_shows: int


class ReservationSourceMetric(BaseModel):
    source: str
    reservations: int
    covers: int
    no_shows: int


class ReservationSummaryResponse(BaseModel):
    total_reservations: int
    total_covers: int
    expected_covers: int = Field(description="Booked covers excluding cancelled reservations.")
    eligible_reservations: int | None
    no_shows: int
    cancelled: int
    no_show_rate: float | None
    cancellation_rate: float | None


class ReservationResponse(BaseModel):
    business_date: date
    location: str | None
    currency: str
    has_data: bool
    summary: ReservationSummaryResponse
    statuses: list[ReservationStatusCount]
    services: list[ReservationServiceMetric]
    time_slots: list[ReservationTimeSlot]
    sources: list[ReservationSourceMetric]


class CampaignMetric(BaseModel):
    provider: str
    campaign_id: str
    campaign_name: str
    location: str
    impressions: int
    clicks: int
    spend: Decimal
    attributed_revenue: Decimal
    roas: Decimal | None
    cpc: Decimal | None


class MarketingSummary(BaseModel):
    spend: Decimal
    attributed_revenue: Decimal
    roas: Decimal | None
    cpc: Decimal | None
    impressions: int
    clicks: int


class MarketingTrendPoint(BaseModel):
    business_date: date
    spend: Decimal | None
    attributed_revenue: Decimal | None
    roas: Decimal | None


class MarketingResponse(BaseModel):
    business_date: date
    location: str | None
    currency: str
    has_data: bool
    summary: MarketingSummary
    campaigns: list[CampaignMetric]
    daily_trend: list[MarketingTrendPoint]


class DailyReportStatementResponse(BaseModel):
    position: int
    metric_key: str
    text: str
    metric_value: Decimal | None
    metric_unit: str | None


class DailyReportResponse(BaseModel):
    id: int
    business_date: date
    generated_at: datetime
    status: str
    required_sources: list[str]
    successful_sources: list[str]
    missing_sources: list[str]
    statements: list[DailyReportStatementResponse]


class AlertResponse(BaseModel):
    id: int
    rule_key: str
    scope_key: str
    location: str | None
    location_name: str | None
    business_date: date
    severity: str
    metric: str
    observed_value: Decimal | None
    threshold: Decimal | None
    unit: str | None
    explanation: str
    acknowledged: bool
    acknowledged_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SyncRunResponse(BaseModel):
    id: int
    run_group_id: str
    provider: str
    business_date: date
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    records_fetched: int
    records_upserted: int
    pages_fetched: int
    attempts: int
    error_message: str | None


class SyncRunAccepted(BaseModel):
    run_group_id: str
    business_date: date
    status: Literal["accepted"] = "accepted"
    providers: list[str]


class ProviderIntegration(BaseModel):
    provider: str
    required: bool
    latest_status: str | None
    latest_run: SyncRunResponse | None
    last_success_at: datetime | None
    last_success_business_date: date | None
    records_fetched: int
    records_upserted: int
    pages_fetched: int
    attempts: int
    error_message: str | None
    data_warning: str | None


class IntegrationResponse(BaseModel):
    business_date: date
    required_sources: list[str]
    successful_sources: list[str]
    missing_sources: list[str]
    report_status: str | None
    latest_successful_sync: datetime | None
    providers: list[ProviderIntegration]


class SchedulerHealth(BaseModel):
    status: Literal["healthy", "stale", "never_started"]
    started_at: datetime | None
    last_seen_at: datetime | None
    next_run_at: datetime | None


class JobRun(BaseModel):
    run_group_id: str
    trigger: str
    business_date: date
    status: Literal["running", "success", "failed"]
    failed_providers: int
    started_at: datetime
    finished_at: datetime | None


class JobStatusResponse(BaseModel):
    scheduler: SchedulerHealth
    last_run: JobRun | None
    last_success: JobRun | None
    last_scheduled_run: JobRun | None
