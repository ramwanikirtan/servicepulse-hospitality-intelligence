"""Data quality: bad records, reconciliation with the sources, and N/A rules."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app import cli
from app.connectors import GoogleAdsConnector, MetaAdsConnector, ToastConnector
from app.connectors.errors import PayloadValidationError
from app.models import Expense, Order, Reservation, SyncRun
from app.seeding.generator import generate_dataset
from app.services.metrics import sales_for_date
from app.services.reconciliation import reconcile
from fastapi.testclient import TestClient
from mock_providers.app.main import app as mock_app
from mock_providers.app.main import store as mock_store
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from support import (
    DEMO_DATE,
    PROVIDERS,
    dispose_test_engine,
    make_api_client,
    make_test_engine,
    make_test_settings,
    run_pipeline_for,
    source_campaigns,
    source_reservations,
)

DAYS = [DEMO_DATE - timedelta(days=offset) for offset in range(7, 0, -1)]
LOCATIONS = [None, "mayfair", "soho", "chelsea"]


# --- Every dashboard total equals its source ---------------------------------
# These share one seeded database, so they run before tests that recreate it.


@pytest.fixture(scope="module")
def week():
    engine = make_test_engine()
    settings = make_test_settings(connector_page_size=25)
    dataset = generate_dataset(DEMO_DATE, days=7)
    mock_store.load_dataset(dataset)
    with TestClient(mock_app, base_url="http://mock-providers") as mock_http:
        for day in DAYS:
            run_pipeline_for(engine, mock_http, settings, day)
        with make_api_client(engine, settings=settings) as api:
            yield SimpleNamespace(
                engine=engine, settings=settings, dataset=dataset, api=api, mock_http=mock_http
            )
    mock_store.load_dataset({})
    dispose_test_engine(engine)


def select_rows(rows: list[dict], day: date, location: str | None) -> list[dict]:
    return [
        row
        for row in rows
        if row["business_date"] == day.isoformat() and location in (None, row["location"])
    ]


def total(rows: list[dict], field: str) -> Decimal:
    return sum((Decimal(row[field]) for row in rows), Decimal("0"))


def test_database_counts_match_source_counts(week) -> None:
    with Session(week.engine) as session:
        for model, provider, rows in (
            (Order, "toast", week.dataset["toast"]["orders"]),
            (Reservation, "opentable", week.dataset["opentable"]["reservations"]),
            (Reservation, "resy", week.dataset["resy"]["reservations"]),
            (Expense, "quickbooks", week.dataset["quickbooks"]["expenses"]),
        ):
            stored = select(func.count(model.id)).where(model.provider == provider)
            for day in DAYS:
                expected = sum(1 for row in rows if row["business_date"] == day.isoformat())
                assert session.scalar(stored.where(model.business_date == day)) == expected > 0


@pytest.mark.parametrize("location", LOCATIONS)
def test_dashboard_totals_match_source_totals_every_day(week, location: str | None) -> None:
    for day in DAYS:
        params = {"business_date": day.isoformat()} | ({"location": location} if location else {})

        def get(page: str, params: dict[str, str] = params) -> dict[str, Any]:
            response = week.api.get(f"/api/v1/{page}", params=params)
            assert response.status_code == 200
            return response.json()

        orders = select_rows(week.dataset["toast"]["orders"], day, location)
        refunds = [refund for order in orders for refund in order["refunds"]]
        net = total(orders, "gross_sales") - total(orders, "discounts") - total(refunds, "amount")
        revenue = get("revenue")
        for field in ("gross_sales", "food_sales", "beverage_sales", "discounts"):
            assert Decimal(revenue["summary"][field]) == total(orders, field)
        assert Decimal(revenue["summary"]["refunds"]) == total(refunds, "amount")
        # The same net revenue, however the page splits it up.
        overview = get("overview")
        assert Decimal(overview["metrics"]["net_revenue"]) == net
        assert Decimal(revenue["summary"]["net_revenue"]) == net
        assert Decimal(revenue["daily_trend"][-1]["net_revenue"]) == net
        for split in ("service_split", "hourly", "location_breakdown"):
            parts = [row for row in revenue[split] if row["net_revenue"] is not None]
            assert total(parts, "net_revenue") == net, split

        bookings = select_rows(source_reservations(week.dataset), day, location)
        reservations = get("reservations")["summary"]
        assert reservations["total_reservations"] == len(bookings)
        assert reservations["total_covers"] == sum(row["party_size"] for row in bookings)

        campaigns = select_rows(source_campaigns(week.dataset), day, location)
        marketing = get("marketing")
        assert Decimal(marketing["summary"]["spend"]) == total(campaigns, "spend")
        assert total(marketing["campaigns"], "spend") == total(campaigns, "spend")
        assert Decimal(marketing["summary"]["attributed_revenue"]) == total(
            campaigns, "attributed_revenue"
        )


def test_briefing_revenue_equals_the_overview(week) -> None:
    for day in DAYS:
        params = {"business_date": day.isoformat()}
        overview = week.api.get("/api/v1/overview", params=params).json()
        report = week.api.get("/api/v1/reports/daily", params=params).json()
        figures = {row["metric_key"]: row["metric_value"] for row in report["statements"]}
        assert Decimal(figures["group_net_revenue"]) == Decimal(overview["metrics"]["net_revenue"])


def test_reconcile_command_is_clean_for_a_fully_synced_week(week, capsys) -> None:
    code = cli.main(
        ["reconcile", "--from", DAYS[0].isoformat(), "--to", DAYS[-1].isoformat()],
        settings=week.settings,
        session_factory=sessionmaker(bind=week.engine),
        client=week.mock_http,
    )
    assert code == 0
    assert "0 issue(s) found" in capsys.readouterr().out


# --- Reconciliation finds real problems --------------------------------------

DAY = date(2026, 3, 28)


def test_reconcile_reports_missing_days_lost_rows_and_changed_amounts(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    mock_store.load_dataset(generate_dataset(DEMO_DATE, days=2))
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    with Session(db_engine) as session:
        booking = session.scalars(select(Reservation).where(Reservation.provider == "resy")).first()
        booking.business_date = DAY - timedelta(days=30)
        expense = session.scalars(select(Expense)).first()
        expense.amount += Decimal("0.01")
        session.commit()
        runs_before = session.scalar(select(func.count(SyncRun.id)))
        issues = reconcile(
            session, DAY - timedelta(days=1), DAY, test_settings, mock_client
        )
        assert session.scalar(select(func.count(SyncRun.id))) == runs_before

    by_day: dict[date, dict[str, str]] = defaultdict(dict)
    for issue in issues:
        by_day[issue.business_date][issue.provider] = issue.problem
    # The day before was never synced: a missing day, for every provider.
    assert by_day[DAY - timedelta(days=1)] == dict.fromkeys(PROVIDERS, "no successful sync")
    assert set(by_day[DAY]) == {"resy", "quickbooks"}
    assert "records, database has" in by_day[DAY]["resy"]
    assert "amount total" in by_day[DAY]["quickbooks"]


def test_reconcile_command_reports_an_unreadable_source_and_bad_range(
    db_engine, mock_client: TestClient, test_settings, capsys
) -> None:
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    mock_store.set_fault("toast", 500, None)

    def run(date_from: str, date_to: str) -> int:
        return cli.main(
            ["reconcile", "--from", date_from, "--to", date_to],
            settings=test_settings,
            session_factory=sessionmaker(bind=db_engine),
            client=mock_client,
        )

    assert run("2026-03-28", "2026-03-28") == 1
    assert "2026-03-28 toast: source could not be read" in capsys.readouterr().out
    assert run("2026-03-28", "2026-03-27") == 2


# --- Impossible records are rejected -----------------------------------------


def order(**overrides: Any) -> dict[str, Any]:
    return {
        "id": "toast-1",
        "location": "soho",
        "business_date": "2026-03-28",
        "placed_at": "2026-03-28T12:00:00Z",
        "service": "lunch",
        "covers": 2,
        "gross_sales": "100.00",
        "food_sales": "70.00",
        "beverage_sales": "30.00",
        "discounts": "0.00",
        "tax": "20.00",
        "tips": "0.00",
        "status": "completed",
        "currency": "GBP",
        "refunds": [],
    } | overrides


def refund(amount: str = "10.00", created_at: str = "2026-03-28T13:00:00Z") -> dict[str, str]:
    return {"refund_id": f"re-{amount}", "amount": amount, "created_at": created_at}


def campaign(**overrides: Any) -> dict[str, Any]:
    return {
        "campaign_id": "c-1",
        "campaign_name": "Campaign",
        "location": "soho",
        "business_date": "2026-03-28",
        "impressions": 10,
        "currency": "GBP",
    } | overrides


GOOGLE = campaign(clicks=11, spend="1.00", attributed_revenue="1.00")
META = campaign(link_clicks=11, amount_spent="1.00", purchase_value="1.00")


@pytest.mark.parametrize(
    ("connector_class", "payload", "message"),
    [
        (ToastConnector, order(placed_at="2026-03-28T25:00:00Z"), "invalid at placed_at"),
        (ToastConnector, order(business_date="2026-02-30"), "invalid at business_date"),
        (
            ToastConnector,
            order(refunds=[refund(created_at="2026-03-28T11:59:59Z")]),
            "dated before its order",
        ),
        (ToastConnector, order(discounts="100.01"), "discounts cannot exceed"),
        (ToastConnector, order(refunds=[refund("60.00"), refund("40.01")]), "refunds cannot"),
        (GoogleAdsConnector, GOOGLE, "clicks cannot exceed impressions"),
        (MetaAdsConnector, META, "link_clicks cannot exceed impressions"),
    ],
)
def test_impossible_records_are_rejected(connector_class, payload, message: str) -> None:
    connector = connector_class(httpx.Client(), "http://mock", make_test_settings())
    with pytest.raises(PayloadValidationError, match=message):
        connector.normalize(payload)


def test_full_refund_at_the_order_time_is_accepted() -> None:
    connector = ToastConnector(httpx.Client(), "http://mock", make_test_settings())
    record = connector.normalize(order(refunds=[refund("100.00", "2026-03-28T12:00:00Z")]))
    assert record.refunds[0].amount == Decimal("100.00")


@pytest.mark.parametrize(
    "bad_order",
    [
        pytest.param(order(id="toast-2", currency="USD"), id="wrong currency"),
        pytest.param(order(), id="duplicate"),
        pytest.param(order(id="toast-2", placed_at="2026-03-28T25:00:00Z"), id="bad time"),
    ],
)
def test_one_bad_record_saves_nothing_from_that_provider(
    db_engine, mock_client: TestClient, test_settings, bad_order
) -> None:
    mock_store.load_dataset({"toast": {"orders": [order(), bad_order]}})
    result = run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    assert result.provider_statuses["toast"] == "failed"
    assert result.provider_statuses["opentable"] == "success"
    assert result.report_status == "incomplete"
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(Order.id))) == 0


# --- Money, daylight saving and zero denominators ----------------------------


def test_money_adds_up_exactly_in_pence(db_engine, mock_client, test_settings) -> None:
    orders = [
        order(id=f"o-{index}", gross_sales="0.10", food_sales="0.10", beverage_sales="0.00")
        for index in range(333)
    ]
    mock_store.load_dataset({"toast": {"orders": orders}})
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    with Session(db_engine) as session:
        gross = sales_for_date(session, DAY).gross_sales
    assert isinstance(gross, Decimal)
    assert gross == Decimal("33.30")


@pytest.mark.parametrize(
    ("placed_at", "business_date"),
    [
        ("2026-03-29T00:59:00Z", "2026-03-29"),  # 00:59 GMT, a minute before clocks go forward
        ("2026-03-29T01:00:00Z", "2026-03-29"),  # 02:00 BST, straight after
        ("2026-03-29T22:59:00Z", "2026-03-29"),  # 23:59 BST
        ("2026-03-29T23:00:00Z", "2026-03-30"),  # midnight BST is already the next day
        ("2026-10-25T00:30:00Z", "2026-10-25"),  # first 01:30, BST
        ("2026-10-25T01:30:00Z", "2026-10-25"),  # second 01:30, GMT
        ("2026-10-25T23:30:00Z", "2026-10-25"),  # 23:30 GMT
    ],
)
def test_orders_land_on_the_london_date_when_clocks_change(
    placed_at: str, business_date: str
) -> None:
    connector = ToastConnector(httpx.Client(), "http://mock", make_test_settings())
    record = connector.normalize(order(placed_at=placed_at, business_date=business_date))
    assert record.business_date.isoformat() == business_date
    other_day = record.business_date - timedelta(days=1)
    with pytest.raises(PayloadValidationError, match="does not match Europe/London date"):
        connector.normalize(order(placed_at=placed_at, business_date=other_day.isoformat()))


def test_zero_denominators_and_missing_days_are_null_in_the_api(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    booking = {
        "id": "ot-1",
        "location": "soho",
        "business_date": "2026-03-28",
        "reservation_time": "2026-03-28T19:00:00Z",
        "service": "dinner",
        "party_size": 2,
        "status": "cancelled",
        "source": "website",
    }
    free_campaign = GOOGLE | {"clicks": 0, "spend": "0.00", "attributed_revenue": "0.00"}
    mock_store.load_dataset(
        {
            "opentable": {"reservations": [booking]},
            "google_ads": {"campaigns": [free_campaign]},
        }
    )
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    with make_api_client(db_engine, settings=test_settings) as api:
        overview = api.get("/api/v1/overview").json()
        reservations = api.get("/api/v1/reservations").json()
        marketing = api.get("/api/v1/marketing").json()
        revenue = api.get("/api/v1/revenue").json()
    assert reservations["summary"]["no_show_rate"] is None  # nobody was due to attend
    assert reservations["summary"]["cancellation_rate"] == 100
    assert marketing["summary"]["roas"] is None  # nothing was spent
    assert marketing["summary"]["cpc"] is None
    assert marketing["campaigns"][0]["roas"] is None
    for field in ("net_revenue", "avg_spend_per_guest", "revenue_growth_pct", "no_show_rate"):
        assert overview["metrics"][field] is None
    assert all(value is None for value in revenue["summary"].values())
    assert all(point["net_revenue"] is None for point in revenue["daily_trend"])
