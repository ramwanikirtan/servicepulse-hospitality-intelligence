from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.core.constants import LOCATION_CAPACITY
from app.seeding.generator import generate_dataset

from support import source_campaigns, source_reservations

DEMO_DATE = date(2026, 3, 29)


def _net(order: dict) -> Decimal:
    refunds = sum((Decimal(r["amount"]) for r in order["refunds"]), Decimal("0"))
    return Decimal(order["gross_sales"]) - Decimal(order["discounts"]) - refunds


def test_dataset_shape_covers_90_days_and_future_reservations() -> None:
    dataset = generate_dataset(DEMO_DATE)
    orders = dataset["toast"]["orders"]
    reservations = source_reservations(dataset)
    campaigns = source_campaigns(dataset)

    order_dates = sorted({date.fromisoformat(order["business_date"]) for order in orders})
    assert len(order_dates) == 90
    assert order_dates[0] == DEMO_DATE - timedelta(days=90)
    assert order_dates[-1] == DEMO_DATE - timedelta(days=1)
    assert all(day < DEMO_DATE for day in order_dates)

    reservation_dates = {
        date.fromisoformat(reservation["business_date"]) for reservation in reservations
    }
    assert DEMO_DATE in reservation_dates
    assert DEMO_DATE + timedelta(days=14) in reservation_dates

    assert len({order["id"] for order in orders}) == len(orders)
    assert len({reservation["id"] for reservation in reservations}) == len(reservations)
    assert len(
        {(campaign["campaign_id"], campaign["business_date"]) for campaign in campaigns}
    ) == len(campaigns)
    assert all(campaign["business_date"] < DEMO_DATE.isoformat() for campaign in campaigns)


def test_dataset_is_deterministic() -> None:
    assert generate_dataset(DEMO_DATE, days=14) == generate_dataset(DEMO_DATE, days=14)


def test_every_generated_order_splits_food_and_beverage_exactly() -> None:
    orders = generate_dataset(DEMO_DATE)["toast"]["orders"]
    assert orders
    for order in orders:
        gross = Decimal(order["gross_sales"])
        food = Decimal(order["food_sales"])
        beverage = Decimal(order["beverage_sales"])
        assert food >= 0
        assert beverage >= 0
        assert food + beverage == gross
    assert any(Decimal(order["food_sales"]) > 0 for order in orders)
    assert any(Decimal(order["beverage_sales"]) > 0 for order in orders)


def test_demo_scenarios_trigger_in_raw_dataset() -> None:
    dataset = generate_dataset(DEMO_DATE)
    orders = dataset["toast"]["orders"]
    reservations = source_reservations(dataset)
    campaigns = source_campaigns(dataset)
    yesterday = DEMO_DATE - timedelta(days=1)
    prior_week = yesterday - timedelta(days=7)

    soho_yesterday = [
        r
        for r in reservations
        if r["location"] == "soho" and r["business_date"] == yesterday.isoformat()
    ]
    eligible = [r for r in soho_yesterday if r["status"] in ("seated", "no_show")]
    no_shows = [r for r in eligible if r["status"] == "no_show"]
    assert len(eligible) > 0
    assert (len(no_shows) / len(eligible)) > 0.05

    def location_net(location: str, day: date) -> Decimal:
        return sum(
            (
                _net(order)
                for order in orders
                if order["location"] == location and order["business_date"] == day.isoformat()
            ),
            Decimal("0"),
        )

    current = location_net("chelsea", yesterday)
    prior = location_net("chelsea", prior_week)
    assert prior > 0
    assert ((current - prior) / prior * 100) < Decimal("-15")

    today_covers: dict[tuple[str, str], int] = {}
    for reservation in reservations:
        if (
            reservation["business_date"] == DEMO_DATE.isoformat()
            and reservation["status"] != "cancelled"
        ):
            key = (reservation["location"], reservation["service"])
            today_covers[key] = today_covers.get(key, 0) + reservation["party_size"]
    assert today_covers[("mayfair", "dinner")] > LOCATION_CAPACITY["mayfair"]
    assert today_covers[("mayfair", "lunch")] <= LOCATION_CAPACITY["mayfair"]
    for location in ("soho", "chelsea"):
        for service in ("lunch", "dinner"):
            assert today_covers.get((location, service), 0) <= LOCATION_CAPACITY[location]

    chelsea_ads = [
        c
        for c in campaigns
        if c["location"] == "chelsea" and c["business_date"] == yesterday.isoformat()
    ]
    spend = sum((Decimal(c["spend"]) for c in chelsea_ads), Decimal("0"))
    attributed = sum((Decimal(c["attributed_revenue"]) for c in chelsea_ads), Decimal("0"))
    assert spend > 0
    assert (attributed / spend) < Decimal("2.0")

    late_refunds = [
        refund
        for order in orders
        for refund in order["refunds"]
        if refund["created_at"][:10] > order["business_date"]
    ]
    assert late_refunds, "expected at least one refund processed after the order date"


def test_new_providers_cover_the_same_days_with_unique_ids() -> None:
    dataset = generate_dataset(DEMO_DATE)
    history = {(DEMO_DATE - timedelta(days=offset)).isoformat() for offset in range(1, 91)}
    bookings = dataset["resy"]["reservations"]
    campaigns = dataset["meta_ads"]["campaigns"]
    expenses = dataset["quickbooks"]["expenses"]
    assert {row["business_date"] for row in campaigns} == history
    assert {row["business_date"] for row in expenses} == history
    assert history < {row["business_date"] for row in bookings}
    assert len({row["id"] for row in bookings}) == len(bookings)
    assert len({row["id"] for row in expenses}) == len(expenses)
    assert {row["currency"] for row in campaigns + expenses} == {"GBP"}
