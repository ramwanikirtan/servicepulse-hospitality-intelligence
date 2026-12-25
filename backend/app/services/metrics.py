from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AdPerformance, Order, Refund, Reservation

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")


def to_decimal(value: Any) -> Decimal:
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def rounded(value: Decimal, places: Decimal = TWO_PLACES) -> Decimal:
    return value.quantize(places, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class SalesAggregate:
    has_orders: bool
    gross_sales: Decimal
    discounts: Decimal
    refunds: Decimal
    covers: int
    order_count: int

    @property
    def net_revenue(self) -> Decimal:
        return rounded(self.gross_sales - self.discounts - self.refunds)

    @property
    def net_revenue_or_none(self) -> Decimal | None:
        return self.net_revenue if self.has_orders else None

    @property
    def avg_spend_per_guest(self) -> Decimal | None:
        if self.covers <= 0:
            return None
        return rounded(self.net_revenue / Decimal(self.covers))

    @property
    def avg_order_value(self) -> Decimal | None:
        if self.order_count <= 0:
            return None
        return rounded(self.net_revenue / Decimal(self.order_count))


def sales_for_date(
    session: Session, business_date: date, location_id: int | None = None
) -> SalesAggregate:
    refund_subquery = (
        select(
            Refund.order_id.label("order_id"),
            func.coalesce(func.sum(Refund.amount), 0).label("refund_total"),
        )
        .group_by(Refund.order_id)
        .subquery()
    )
    stmt = (
        select(Order, func.coalesce(refund_subquery.c.refund_total, 0))
        .outerjoin(refund_subquery, Order.id == refund_subquery.c.order_id)
        .where(Order.business_date == business_date)
    )
    if location_id is not None:
        stmt = stmt.where(Order.location_id == location_id)
    rows = session.execute(stmt).all()

    gross = ZERO
    discounts = ZERO
    refunds = ZERO
    covers = 0
    for order, refund_total in rows:
        gross += to_decimal(order.gross_sales)
        discounts += to_decimal(order.discounts)
        refunds += to_decimal(refund_total)
        covers += int(order.covers)
    return SalesAggregate(
        has_orders=bool(rows),
        gross_sales=rounded(gross),
        discounts=rounded(discounts),
        refunds=rounded(refunds),
        covers=covers,
        order_count=len(rows),
    )


@dataclass(frozen=True)
class ReservationSummary:
    total: int
    cancelled: int
    eligible: int
    no_shows: int

    @property
    def no_show_rate_pct(self) -> float | None:
        if self.eligible == 0:
            return None
        rate = (Decimal(self.no_shows) / Decimal(self.eligible)) * Decimal(100)
        return round(float(rate), 2)

    @property
    def cancellation_rate_pct(self) -> float | None:
        if self.total == 0:
            return None
        rate = (Decimal(self.cancelled) / Decimal(self.total)) * Decimal(100)
        return round(float(rate), 2)


def reservation_summary_for_date(
    session: Session, business_date: date, location_id: int | None = None
) -> ReservationSummary:
    stmt = (
        select(Reservation.status, func.count(Reservation.id))
        .where(Reservation.business_date == business_date)
        .group_by(Reservation.status)
    )
    if location_id is not None:
        stmt = stmt.where(Reservation.location_id == location_id)
    counts = {status: int(count) for status, count in session.execute(stmt).all()}
    total = sum(counts.values())
    eligible = counts.get("seated", 0) + counts.get("no_show", 0)
    return ReservationSummary(
        total=total,
        cancelled=counts.get("cancelled", 0),
        eligible=eligible,
        no_shows=counts.get("no_show", 0),
    )


@dataclass(frozen=True)
class ExpectedCovers:
    total: int
    by_service: dict[str, int] = field(default_factory=dict)


def expected_covers_for_date(
    session: Session, business_date: date, location_id: int | None = None
) -> ExpectedCovers:
    stmt = (
        select(Reservation.service, func.coalesce(func.sum(Reservation.party_size), 0))
        .where(
            Reservation.business_date == business_date,
            Reservation.status != "cancelled",
        )
        .group_by(Reservation.service)
    )
    if location_id is not None:
        stmt = stmt.where(Reservation.location_id == location_id)
    by_service: dict[str, int] = {"lunch": 0, "dinner": 0}
    for service, total in session.execute(stmt).all():
        by_service[str(service)] = by_service.get(str(service), 0) + int(total)
    return ExpectedCovers(total=sum(by_service.values()), by_service=by_service)


@dataclass(frozen=True)
class AdAggregate:
    has_ads: bool
    spend: Decimal
    attributed_revenue: Decimal
    impressions: int
    clicks: int

    @property
    def roas(self) -> Decimal | None:
        if self.spend <= 0:
            return None
        return rounded(self.attributed_revenue / self.spend, FOUR_PLACES)

    @property
    def cpc(self) -> Decimal | None:
        if self.clicks <= 0:
            return None
        return rounded(self.spend / Decimal(self.clicks))


def ads_for_date(
    session: Session, business_date: date, location_id: int | None = None
) -> AdAggregate:
    stmt = select(
        func.count(AdPerformance.id),
        func.coalesce(func.sum(AdPerformance.spend), 0),
        func.coalesce(func.sum(AdPerformance.attributed_revenue), 0),
        func.coalesce(func.sum(AdPerformance.impressions), 0),
        func.coalesce(func.sum(AdPerformance.clicks), 0),
    ).where(AdPerformance.business_date == business_date)
    if location_id is not None:
        stmt = stmt.where(AdPerformance.location_id == location_id)
    count, spend, attributed, impressions, clicks = session.execute(stmt).one()
    return AdAggregate(
        has_ads=bool(count),
        spend=rounded(to_decimal(spend)),
        attributed_revenue=rounded(to_decimal(attributed)),
        impressions=int(impressions or 0),
        clicks=int(clicks or 0),
    )


def growth_pct(current_net: Decimal | None, prior_net: Decimal | None) -> float | None:
    if current_net is None or prior_net is None or prior_net <= 0:
        return None
    change = ((current_net - prior_net) / prior_net) * Decimal(100)
    return round(float(change), 2)
