from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.errors import ConnectorError
from app.connectors.types import (
    NormalizedAdPerformance,
    NormalizedExpense,
    NormalizedOrder,
    NormalizedReservation,
)
from app.models import AdPerformance, Expense, Location, Order, Refund, Reservation


def get_location_map(session: Session) -> dict[str, int]:
    return {location.slug: location.id for location in session.scalars(select(Location))}


def _location_id(location_map: dict[str, int], slug: str) -> int:
    if slug not in location_map:
        raise ConnectorError(f"location '{slug}' is not configured in the database")
    return location_map[slug]


def upsert_orders(
    session: Session,
    records: list[NormalizedOrder],
    location_map: dict[str, int] | None = None,
) -> int:
    locations = location_map or get_location_map(session)
    for record in records:
        location_id = _location_id(locations, record.location_slug)
        order = session.scalar(
            select(Order).where(
                Order.provider == record.provider,
                Order.external_id == record.external_id,
            )
        )
        if order is None:
            order = Order(provider=record.provider, external_id=record.external_id)
            session.add(order)
        order.location_id = location_id
        order.business_date = record.business_date
        order.placed_at = record.placed_at
        order.service = record.service
        order.covers = record.covers
        order.gross_sales = record.gross_sales
        order.food_sales = record.food_sales
        order.beverage_sales = record.beverage_sales
        order.discounts = record.discounts
        order.tax = record.tax
        order.tips = record.tips
        order.status = record.status
        order.currency = record.currency
        session.flush()

        existing_for_order = list(
            session.scalars(select(Refund).where(Refund.order_id == order.id))
        )
        existing_by_external = {row.external_id: row for row in existing_for_order}
        payload_refund_ids = {refund.external_id for refund in record.refunds}
        for refund in record.refunds:
            row = existing_by_external.get(refund.external_id)
            if row is None:
                row = session.scalar(
                    select(Refund).where(
                        Refund.provider == record.provider,
                        Refund.external_id == refund.external_id,
                    )
                )
            if row is None:
                row = Refund(
                    provider=record.provider,
                    external_id=refund.external_id,
                    order_id=order.id,
                )
                session.add(row)
            row.order_id = order.id
            row.amount = refund.amount
            row.refunded_at = refund.refunded_at
            row.business_date = order.business_date
        for row in existing_for_order:
            if row.external_id not in payload_refund_ids:
                session.delete(row)
    session.flush()
    return len(records)


def upsert_reservations(
    session: Session,
    records: list[NormalizedReservation],
    location_map: dict[str, int] | None = None,
) -> int:
    locations = location_map or get_location_map(session)
    for record in records:
        location_id = _location_id(locations, record.location_slug)
        reservation = session.scalar(
            select(Reservation).where(
                Reservation.provider == record.provider,
                Reservation.external_id == record.external_id,
            )
        )
        if reservation is None:
            reservation = Reservation(provider=record.provider, external_id=record.external_id)
            session.add(reservation)
        reservation.location_id = location_id
        reservation.business_date = record.business_date
        reservation.service = record.service
        reservation.reserved_at = record.reserved_at
        reservation.party_size = record.party_size
        reservation.status = record.status
        reservation.source = record.source
    session.flush()
    return len(records)


def upsert_ads(
    session: Session,
    records: list[NormalizedAdPerformance],
    location_map: dict[str, int] | None = None,
) -> int:
    locations = location_map or get_location_map(session)
    for record in records:
        location_id = _location_id(locations, record.location_slug)
        ad_row = session.scalar(
            select(AdPerformance).where(
                AdPerformance.provider == record.provider,
                AdPerformance.campaign_id == record.campaign_id,
                AdPerformance.business_date == record.business_date,
            )
        )
        if ad_row is None:
            ad_row = AdPerformance(
                provider=record.provider,
                campaign_id=record.campaign_id,
                business_date=record.business_date,
            )
            session.add(ad_row)
        ad_row.campaign_name = record.campaign_name
        ad_row.location_id = location_id
        ad_row.impressions = record.impressions
        ad_row.clicks = record.clicks
        ad_row.spend = record.spend
        ad_row.attributed_revenue = record.attributed_revenue
        ad_row.currency = record.currency
    session.flush()
    return len(records)


def upsert_expenses(
    session: Session,
    records: list[NormalizedExpense],
    location_map: dict[str, int] | None = None,
) -> int:
    locations = location_map or get_location_map(session)
    for record in records:
        location_id = _location_id(locations, record.location_slug)
        expense = session.scalar(
            select(Expense).where(
                Expense.provider == record.provider,
                Expense.external_id == record.external_id,
            )
        )
        if expense is None:
            expense = Expense(provider=record.provider, external_id=record.external_id)
            session.add(expense)
        expense.location_id = location_id
        expense.business_date = record.business_date
        expense.category = record.category
        expense.vendor = record.vendor
        expense.amount = record.amount
        expense.currency = record.currency
    session.flush()
    return len(records)
