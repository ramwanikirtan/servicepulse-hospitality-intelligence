from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class NormalizedRefund:
    external_id: str
    amount: Decimal
    refunded_at: datetime


@dataclass(frozen=True)
class NormalizedOrder:
    provider: str
    external_id: str
    location_slug: str
    business_date: date
    placed_at: datetime
    service: str
    covers: int
    gross_sales: Decimal
    food_sales: Decimal
    beverage_sales: Decimal
    discounts: Decimal
    tax: Decimal
    tips: Decimal
    status: str
    currency: str
    refunds: tuple[NormalizedRefund, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class NormalizedReservation:
    provider: str
    external_id: str
    location_slug: str
    business_date: date
    service: str
    reserved_at: datetime
    party_size: int
    status: str
    source: str


@dataclass(frozen=True)
class NormalizedAdPerformance:
    provider: str
    campaign_id: str
    campaign_name: str
    location_slug: str
    business_date: date
    impressions: int
    clicks: int
    spend: Decimal
    attributed_revenue: Decimal
    currency: str


@dataclass(frozen=True)
class NormalizedExpense:
    provider: str
    external_id: str
    location_slug: str
    business_date: date
    category: str
    vendor: str
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class FetchResult:
    records: list[object]
    pages_fetched: int
    attempts: int
