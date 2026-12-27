"""Resy, Meta Ads and QuickBooks: every connector rule, checked for each provider."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from app.connectors import MetaAdsConnector, QuickBooksConnector, ResyConnector
from app.connectors.errors import ConnectorError, PayloadValidationError
from app.models import AdPerformance, Expense, Reservation, SyncRun
from app.services.analytics import build_marketing_response
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from support import make_test_settings, run_pipeline_for

DAY = date(2026, 3, 28)
RESY = {
    "id": "resy-1",
    "venue": "soho",
    "business_date": "2026-03-28",
    "starts_at": "2026-03-28T19:30:00Z",
    "shift": "dinner",
    "num_seats": 4,
    "status": "finished",
    "channel": "resy_app",
}
META = {
    "campaign_id": "meta-soho-social",
    "campaign_name": "Soho Social",
    "location": "soho",
    "business_date": "2026-03-28",
    "impressions": 4000,
    "link_clicks": 80,
    "amount_spent": "100.10",
    "purchase_value": "300.30",
    "currency": "GBP",
}
EXPENSE = {
    "id": "qb-1",
    "location": "soho",
    "business_date": "2026-03-28",
    "category": "food_cost",
    "vendor": "Harbour Lane Produce",
    "amount": "720.45",
    "currency": "GBP",
}
CASES = [
    pytest.param(ResyConnector, RESY, "id", id="resy"),
    pytest.param(MetaAdsConnector, META, "campaign_id", id="meta_ads"),
    pytest.param(QuickBooksConnector, EXPENSE, "id", id="quickbooks"),
]


def connector_for(connector_class, handler, **settings: Any):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return connector_class(client, "http://mock", make_test_settings(**settings))


def page(*items: dict[str, Any], next_cursor: str | None = None) -> httpx.Response:
    return httpx.Response(200, json={"items": list(items), "next_cursor": next_cursor})


@pytest.mark.parametrize(("connector_class", "payload", "id_key"), CASES)
def test_fetch_follows_every_page(connector_class, payload, id_key) -> None:
    pages = {
        None: page(payload | {id_key: "a"}, payload | {id_key: "b"}, next_cursor="2"),
        "2": page(payload | {id_key: "c"}),
    }
    connector = connector_for(
        connector_class, lambda request: pages[request.url.params.get("cursor")]
    )
    result = connector.fetch(DAY)
    assert len(result.records) == 3
    assert result.pages_fetched == 2


@pytest.mark.parametrize("status_code", [429, 500])
@pytest.mark.parametrize(("connector_class", "payload", "id_key"), CASES)
def test_temporary_errors_are_retried(connector_class, payload, id_key, status_code) -> None:
    responses = [httpx.Response(status_code), page(payload)]
    result = connector_for(connector_class, lambda request: responses.pop(0)).fetch(DAY)
    assert len(result.records) == 1
    assert result.attempts == 2


@pytest.mark.parametrize("status_code", [429, 500])
@pytest.mark.parametrize(("connector_class", "payload", "id_key"), CASES)
def test_permanent_errors_stop_after_three_attempts(
    connector_class, payload, id_key, status_code
) -> None:
    connector = connector_for(connector_class, lambda request: httpx.Response(status_code))
    with pytest.raises(ConnectorError, match=f"HTTP {status_code} after 3 attempts") as error:
        connector.fetch(DAY)
    assert error.value.attempts == 3


@pytest.mark.parametrize(("connector_class", "payload", "id_key"), CASES)
def test_timeouts_use_the_configured_limit_and_are_retried(
    connector_class, payload, id_key
) -> None:
    limits = []

    def handler(request: httpx.Request) -> httpx.Response:
        limits.append(request.extensions["timeout"]["read"])
        raise httpx.ReadTimeout("too slow", request=request)

    connector = connector_for(connector_class, handler, http_timeout_seconds=1.5)
    with pytest.raises(ConnectorError, match="too slow after 3 attempts"):
        connector.fetch(DAY)
    assert limits == [1.5, 1.5, 1.5]


@pytest.mark.parametrize(("connector_class", "payload", "id_key"), CASES)
def test_duplicate_ids_and_wrong_dates_are_rejected(connector_class, payload, id_key) -> None:
    with pytest.raises(PayloadValidationError, match="duplicate"):
        connector_for(connector_class, lambda request: page(payload, payload)).fetch(DAY)
    with pytest.raises(PayloadValidationError, match="requested"):
        connector_for(connector_class, lambda request: page(payload)).fetch(date(2026, 3, 27))


@pytest.mark.parametrize(
    ("connector_class", "payload", "overrides", "message"),
    [
        (ResyConnector, RESY, {"venue": "leeds"}, "unknown location"),
        (ResyConnector, RESY, {"status": "pending"}, "invalid at status"),
        (ResyConnector, RESY, {"num_seats": 0}, "invalid at num_seats"),
        (ResyConnector, RESY, {"starts_at": "2026-03-28T19:30:00"}, "include a timezone"),
        (ResyConnector, RESY, {"starts_at": "2026-03-29T19:30:00Z"}, "does not match"),
        (MetaAdsConnector, META, {"location": "leeds"}, "unknown location"),
        (MetaAdsConnector, META, {"currency": "USD"}, "unsupported currency"),
        (MetaAdsConnector, META, {"amount_spent": "-1.00"}, "invalid at amount_spent"),
        (MetaAdsConnector, META, {"unexpected": 1}, "invalid at unexpected"),
        (QuickBooksConnector, EXPENSE, {"location": "leeds"}, "unknown location"),
        (QuickBooksConnector, EXPENSE, {"currency": "EUR"}, "unsupported currency"),
        (QuickBooksConnector, EXPENSE, {"amount": "0.00"}, "invalid at amount"),
        (QuickBooksConnector, EXPENSE, {"category": "misc"}, "invalid at category"),
    ],
)
def test_invalid_records_are_rejected(connector_class, payload, overrides, message) -> None:
    connector = connector_for(connector_class, lambda request: page())
    with pytest.raises(PayloadValidationError, match=message):
        connector.normalize(payload | overrides)


@pytest.mark.parametrize(
    ("resy_status", "expected"),
    [
        ("booked", "confirmed"),
        ("finished", "seated"),
        ("no_show", "no_show"),
        ("cancelled", "cancelled"),
    ],
)
def test_resy_statuses_map_to_internal_statuses(resy_status: str, expected: str) -> None:
    connector = connector_for(ResyConnector, lambda request: page())
    assert connector.normalize(RESY | {"status": resy_status}).status == expected


def test_resy_can_fetch_upcoming_bookings() -> None:
    seen: list[httpx.QueryParams] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params)
        return page()

    connector_for(ResyConnector, handler).fetch(DAY, include_future=True)
    assert seen[0]["date_from"] == "2026-03-28"
    assert seen[0]["date_to"] == "2026-04-11"


def test_new_providers_reach_the_database_without_duplicates(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    dataset = {
        "resy": {"reservations": [RESY]},
        "meta_ads": {"campaigns": [META]},
        "quickbooks": {"expenses": [EXPENSE]},
    }
    for amount in ("720.45", "700.00"):  # the second run carries a correction
        dataset["quickbooks"]["expenses"] = [EXPENSE | {"amount": amount}]
        assert mock_client.post("/control/dataset", json=dataset).status_code == 200
        result = run_pipeline_for(db_engine, mock_client, test_settings, DAY)
        assert set(result.provider_statuses.values()) == {"success"}

    with Session(db_engine) as session:
        booking = session.scalars(select(Reservation)).one()
        assert (booking.provider, booking.party_size, booking.status) == ("resy", 4, "seated")
        ad_row = session.scalars(select(AdPerformance)).one()
        assert (ad_row.provider, ad_row.clicks) == ("meta_ads", 80)
        assert ad_row.spend == Decimal("100.10")
        expense = session.scalars(select(Expense)).one()
        assert (expense.category, expense.amount) == ("food_cost", Decimal("700.00"))


def test_quickbooks_failure_is_recorded_but_does_not_block_the_report(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    fault = {"provider": "quickbooks", "status_code": 500}
    assert mock_client.post("/control/faults", json=fault).status_code == 200
    result = run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    assert result.provider_statuses["quickbooks"] == "failed"
    assert result.report_status == "complete"
    with Session(db_engine) as session:
        run = session.scalars(select(SyncRun).where(SyncRun.provider == "quickbooks")).one()
        assert (run.status, run.attempts) == ("failed", 3)


def test_same_campaign_id_on_two_platforms_stays_separate(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    google = {
        "campaign_id": META["campaign_id"],
        "campaign_name": "Soho Search",
        "location": "soho",
        "business_date": "2026-03-28",
        "impressions": 10,
        "clicks": 1,
        "spend": "50.00",
        "attributed_revenue": "150.00",
        "currency": "GBP",
    }
    dataset = {"google_ads": {"campaigns": [google]}, "meta_ads": {"campaigns": [META]}}
    assert mock_client.post("/control/dataset", json=dataset).status_code == 200
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    with Session(db_engine) as session:
        marketing = build_marketing_response(session, DAY, None, test_settings)
    assert [(row.provider, row.spend) for row in marketing.campaigns] == [
        ("meta_ads", Decimal("100.10")),
        ("google_ads", Decimal("50.00")),
    ]
    assert marketing.summary.spend == Decimal("150.10")


def test_marketing_trend_has_a_gap_until_every_ad_platform_has_synced(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    def trend_spend() -> Decimal | None:
        with Session(db_engine) as session:
            return build_marketing_response(session, DAY, None, test_settings).daily_trend[-1].spend

    assert (
        mock_client.post(
            "/control/dataset", json={"meta_ads": {"campaigns": [META]}}
        ).status_code
        == 200
    )
    fault = {"provider": "google_ads", "status_code": 500}
    assert mock_client.post("/control/faults", json=fault).status_code == 200
    run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    assert trend_spend() is None

    assert mock_client.delete("/control/faults").status_code == 200
    run_pipeline_for(db_engine, mock_client, test_settings, DAY, providers=["google_ads"])
    assert trend_spend() == Decimal("100.10")

    # A later failed re-sync does not hide figures that were already stored.
    assert mock_client.post("/control/faults", json=fault).status_code == 200
    run_pipeline_for(db_engine, mock_client, test_settings, DAY, providers=["google_ads"])
    assert trend_spend() == Decimal("100.10")
