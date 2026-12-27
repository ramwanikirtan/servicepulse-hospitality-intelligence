from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from app.models import AdPerformance, Location, Order, Refund, Reservation
from app.services.metrics import (
    AdAggregate,
    ReservationSummary,
    SalesAggregate,
    ads_for_date,
    expected_covers_for_date,
    growth_pct,
    hourly_sales_for_date,
    reservation_summary_for_date,
    sales_by_service_for_date,
    sales_for_date,
)
from sqlalchemy import select
from sqlalchemy.orm import Session


def test_sales_aggregate_net_revenue_and_zero_denominators() -> None:
    aggregate = SalesAggregate(
        has_orders=True,
        gross_sales=Decimal("100.00"),
        discounts=Decimal("10.00"),
        refunds=Decimal("5.00"),
        covers=0,
        order_count=0,
    )
    assert aggregate.net_revenue == Decimal("85.00")
    assert aggregate.avg_spend_per_guest is None
    assert aggregate.avg_order_value is None
    assert aggregate.net_revenue_or_none == Decimal("85.00")

    missing = SalesAggregate(
        has_orders=False,
        gross_sales=Decimal("0.00"),
        discounts=Decimal("0.00"),
        refunds=Decimal("0.00"),
        covers=0,
        order_count=0,
    )
    assert missing.net_revenue_or_none is None
    assert missing.avg_spend_per_guest is None


def test_growth_pct_returns_none_for_missing_or_zero_denominators() -> None:
    assert growth_pct(None, Decimal("100")) is None
    assert growth_pct(Decimal("100"), None) is None
    assert growth_pct(Decimal("100"), Decimal("0")) is None
    assert growth_pct(Decimal("70"), Decimal("100")) == -30.0
    assert growth_pct(Decimal("125"), Decimal("100")) == 25.0


def test_reservation_summary_rates() -> None:
    empty = ReservationSummary(total=0, cancelled=0, eligible=0, no_shows=0)
    assert empty.no_show_rate_pct is None
    assert empty.cancellation_rate_pct is None

    summary = ReservationSummary(total=40, cancelled=4, eligible=30, no_shows=3)
    assert summary.no_show_rate_pct == 10.0
    assert summary.cancellation_rate_pct == 10.0


def test_ad_aggregate_roas_and_cpc_zero_denominators() -> None:
    no_spend = AdAggregate(
        has_ads=True,
        spend=Decimal("0.00"),
        attributed_revenue=Decimal("10.00"),
        impressions=100,
        clicks=0,
    )
    assert no_spend.roas is None
    assert no_spend.cpc is None

    normal = AdAggregate(
        has_ads=True,
        spend=Decimal("100.00"),
        attributed_revenue=Decimal("150.00"),
        impressions=1000,
        clicks=40,
    )
    assert normal.roas == Decimal("1.5000")
    assert normal.cpc == Decimal("2.50")


def test_metric_queries_use_db_values(db_session: Session) -> None:
    mayfair = db_session.scalar(select(Location).where(Location.slug == "mayfair"))
    assert mayfair is not None
    day = date(2026, 3, 28)
    placed = datetime(2026, 3, 28, 12, 0, tzinfo=UTC)

    order_with_refund = Order(
        provider="toast",
        external_id="o-1",
        location_id=mayfair.id,
        business_date=day,
        placed_at=placed,
        service="lunch",
        covers=4,
        gross_sales=Decimal("120.00"),
        food_sales=Decimal("80.00"),
        beverage_sales=Decimal("40.00"),
        discounts=Decimal("10.00"),
        tax=Decimal("22.00"),
        tips=Decimal("5.00"),
        status="completed",
    )
    order_plain = Order(
        provider="toast",
        external_id="o-2",
        location_id=mayfair.id,
        business_date=day,
        placed_at=placed,
        service="dinner",
        covers=2,
        gross_sales=Decimal("80.00"),
        food_sales=Decimal("50.00"),
        beverage_sales=Decimal("30.00"),
        discounts=Decimal("0.00"),
        tax=Decimal("16.00"),
        tips=Decimal("0.00"),
        status="completed",
    )
    db_session.add_all([order_with_refund, order_plain])
    db_session.flush()
    db_session.add(
        Refund(
            provider="toast",
            external_id="r-1",
            order_id=order_with_refund.id,
            amount=Decimal("25.00"),
            refunded_at=placed,
            business_date=day,
        )
    )
    db_session.add_all(
        [
            Reservation(
                provider="opentable",
                external_id="res-1",
                location_id=mayfair.id,
                business_date=day,
                service="lunch",
                reserved_at=placed,
                party_size=4,
                status="seated",
                source="website",
            ),
            Reservation(
                provider="opentable",
                external_id="res-2",
                location_id=mayfair.id,
                business_date=day,
                service="lunch",
                reserved_at=placed,
                party_size=4,
                status="no_show",
                source="website",
            ),
            Reservation(
                provider="opentable",
                external_id="res-3",
                location_id=mayfair.id,
                business_date=day,
                service="lunch",
                reserved_at=placed,
                party_size=4,
                status="cancelled",
                source="website",
            ),
            Reservation(
                provider="opentable",
                external_id="res-4",
                location_id=mayfair.id,
                business_date=day,
                service="dinner",
                reserved_at=placed,
                party_size=6,
                status="confirmed",
                source="website",
            ),
            AdPerformance(
                provider="google_ads",
                campaign_id="c-1",
                campaign_name="Search",
                location_id=mayfair.id,
                business_date=day,
                impressions=1000,
                clicks=50,
                spend=Decimal("100.00"),
                attributed_revenue=Decimal("180.00"),
                currency="GBP",
            ),
            AdPerformance(
                provider="google_ads",
                campaign_id="c-2",
                campaign_name="PMAX",
                location_id=mayfair.id,
                business_date=day,
                impressions=500,
                clicks=20,
                spend=Decimal("50.00"),
                attributed_revenue=Decimal("70.00"),
                currency="GBP",
            ),
        ]
    )
    db_session.commit()

    sales = sales_for_date(db_session, day, mayfair.id)
    assert sales.gross_sales == Decimal("200.00")
    assert sales.food_sales == Decimal("130.00")
    assert sales.beverage_sales == Decimal("70.00")
    assert sales.discounts == Decimal("10.00")
    assert sales.refunds == Decimal("25.00")
    assert sales.net_revenue == Decimal("165.00")
    assert sales.covers == 6
    assert sales.order_count == 2
    assert sales.avg_spend_per_guest == Decimal("27.50")

    by_service = sales_by_service_for_date(db_session, day, mayfair.id)
    assert by_service["lunch"].food_sales == Decimal("80.00")
    assert by_service["lunch"].beverage_sales == Decimal("40.00")
    assert by_service["dinner"].food_sales == Decimal("50.00")
    assert by_service["dinner"].beverage_sales == Decimal("30.00")

    buckets = hourly_sales_for_date(db_session, day, mayfair.id)
    assert len(buckets) == 24
    lunch_hour = buckets[12]
    assert lunch_hour["orders"] == 2
    assert lunch_hour["food_sales"] == Decimal("130.00")
    assert lunch_hour["beverage_sales"] == Decimal("70.00")

    reservations = reservation_summary_for_date(db_session, day, mayfair.id)
    assert reservations.total == 4
    assert reservations.cancelled == 1
    assert reservations.eligible == 2
    assert reservations.no_shows == 1
    assert reservations.no_show_rate_pct == 50.0

    covers = expected_covers_for_date(db_session, day, mayfair.id)
    assert covers.total == 14
    assert covers.by_service == {"lunch": 8, "dinner": 6}

    ads = ads_for_date(db_session, day, mayfair.id)
    assert ads.spend == Decimal("150.00")
    assert ads.attributed_revenue == Decimal("250.00")
    assert ads.roas == Decimal("1.6667")
    assert ads.cpc == Decimal("2.14")


def test_food_beverage_unknown_for_legacy_or_mixed_orders(db_session: Session) -> None:
    mayfair = db_session.scalar(select(Location).where(Location.slug == "mayfair"))
    assert mayfair is not None
    day = date(2026, 3, 27)
    placed = datetime(2026, 3, 27, 12, 0, tzinfo=UTC)
    db_session.add_all(
        [
            Order(
                provider="toast",
                external_id="legacy-1",
                location_id=mayfair.id,
                business_date=day,
                placed_at=placed,
                service="lunch",
                covers=2,
                gross_sales=Decimal("100.00"),
                discounts=Decimal("0.00"),
                tax=Decimal("20.00"),
                tips=Decimal("0.00"),
                status="completed",
            ),
            Order(
                provider="toast",
                external_id="known-1",
                location_id=mayfair.id,
                business_date=day,
                placed_at=placed,
                service="lunch",
                covers=1,
                gross_sales=Decimal("50.00"),
                food_sales=Decimal("30.00"),
                beverage_sales=Decimal("20.00"),
                discounts=Decimal("0.00"),
                tax=Decimal("10.00"),
                tips=Decimal("0.00"),
                status="completed",
            ),
        ]
    )
    db_session.commit()

    sales = sales_for_date(db_session, day, mayfair.id)
    assert sales.gross_sales == Decimal("150.00")
    assert sales.food_sales is None
    assert sales.beverage_sales is None

    lunch = sales_by_service_for_date(db_session, day, mayfair.id)["lunch"]
    assert lunch.food_sales is None
    assert lunch.beverage_sales is None

    bucket = hourly_sales_for_date(db_session, day, mayfair.id)[12]
    assert bucket["orders"] == 2
    assert bucket["food_sales"] is None
    assert bucket["beverage_sales"] is None

    empty = sales_for_date(db_session, date(2026, 3, 26), mayfair.id)
    assert empty.has_orders is False
    assert empty.food_sales is None
    assert empty.beverage_sales is None


def test_hourly_sales_use_london_local_hours_across_dst(
    db_session: Session, test_settings
) -> None:
    mayfair = db_session.scalar(select(Location).where(Location.slug == "mayfair"))
    assert mayfair is not None
    day = date(2026, 3, 29)
    entries = [
        ("dst-midnight", datetime(2026, 3, 29, 0, 30, tzinfo=UTC), "10.00"),
        ("dst-post-jump", datetime(2026, 3, 29, 1, 30, tzinfo=UTC), "20.00"),
        ("dst-late", datetime(2026, 3, 29, 22, 30, tzinfo=UTC), "30.00"),
    ]
    for external_id, placed_at, gross in entries:
        gross_decimal = Decimal(gross)
        db_session.add(
            Order(
                provider="toast",
                external_id=external_id,
                location_id=mayfair.id,
                business_date=day,
                placed_at=placed_at,
                service="dinner",
                covers=2,
                gross_sales=gross_decimal,
                food_sales=Decimal("10.00"),
                beverage_sales=gross_decimal - Decimal("10.00"),
                discounts=Decimal("0.00"),
                tax=Decimal("0.00"),
                tips=Decimal("0.00"),
                status="completed",
            )
        )
    db_session.commit()

    buckets = hourly_sales_for_date(db_session, day, mayfair.id, test_settings)
    by_hour = {int(row["hour"]): row for row in buckets}
    assert len(by_hour) == 24
    assert by_hour[0]["orders"] == 1
    assert by_hour[0]["net_revenue"] == Decimal("10.00")
    assert by_hour[1]["orders"] == 0
    assert by_hour[1]["net_revenue"] is None
    assert by_hour[1]["food_sales"] is None
    assert by_hour[2]["orders"] == 1
    assert by_hour[2]["net_revenue"] == Decimal("20.00")
    assert by_hour[23]["orders"] == 1
    assert by_hour[23]["net_revenue"] == Decimal("30.00")


def test_hourly_sales_merge_the_repeated_autumn_hour(db_session: Session, test_settings) -> None:
    """01:00 happens twice when clocks go back; both hours belong to local bucket 1."""
    soho = db_session.scalar(select(Location).where(Location.slug == "soho"))
    assert soho is not None
    day = date(2026, 10, 25)
    for index, placed_at in enumerate(
        [
            datetime(2026, 10, 24, 23, 30, tzinfo=UTC),  # 00:30 BST
            datetime(2026, 10, 25, 0, 30, tzinfo=UTC),  # 01:30 BST
            datetime(2026, 10, 25, 1, 30, tzinfo=UTC),  # 01:30 GMT
        ]
    ):
        db_session.add(
            Order(
                provider="toast",
                external_id=f"autumn-{index}",
                location_id=soho.id,
                business_date=day,
                placed_at=placed_at,
                service="dinner",
                covers=1,
                gross_sales=Decimal("10.00"),
                food_sales=Decimal("6.00"),
                beverage_sales=Decimal("4.00"),
                status="completed",
            )
        )
    db_session.commit()

    buckets = hourly_sales_for_date(db_session, day, soho.id, test_settings)
    orders_by_hour = {int(row["hour"]): row["orders"] for row in buckets if row["orders"]}
    assert orders_by_hour == {0: 1, 1: 2}
    assert buckets[1]["net_revenue"] == Decimal("20.00")
