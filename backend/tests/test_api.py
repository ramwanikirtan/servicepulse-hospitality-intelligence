from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from app.api.deps import get_db
from app.core.config import get_settings
from app.main import create_app
from app.seeding.generator import generate_dataset
from fastapi.testclient import TestClient
from mock_providers.app.main import app as mock_app
from mock_providers.app.main import store as mock_store
from sqlalchemy.orm import Session

from support import (
    DEMO_DATE,
    dispose_test_engine,
    make_test_engine,
    make_test_settings,
    run_pipeline_for,
)

YESTERDAY = DEMO_DATE - timedelta(days=1)
PRIOR_WEEK = YESTERDAY - timedelta(days=7)
STALE_DATE = DEMO_DATE - timedelta(days=2)


def make_api_client(engine) -> TestClient:
    application = create_app()

    def override_get_db():
        session = Session(engine, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_settings] = lambda: make_test_settings(
        connector_page_size=25
    )
    return TestClient(application)


@pytest.fixture(scope="module")
def seeded_api():
    engine = make_test_engine()
    settings = make_test_settings(connector_page_size=25)
    dataset = generate_dataset(DEMO_DATE, days=14)
    mock_store.load_dataset({})
    mock_store.clear_faults()
    with TestClient(mock_app, base_url="http://mock-providers") as mock_http:
        assert mock_http.post("/control/dataset", json=dataset).status_code == 200
        run_pipeline_for(engine, mock_http, settings, PRIOR_WEEK)
        assert (
            mock_http.post(
                "/control/faults", json={"provider": "google_ads", "status_code": 500}
            ).status_code
            == 200
        )
        try:
            run_pipeline_for(engine, mock_http, settings, STALE_DATE)
        finally:
            assert mock_http.delete("/control/faults").status_code == 200
        run_pipeline_for(engine, mock_http, settings, YESTERDAY)
        run_pipeline_for(engine, mock_http, settings, DEMO_DATE)
    with make_api_client(engine) as client:
        yield SimpleNamespace(client=client, dataset=dataset, engine=engine)
    dispose_test_engine(engine)
    mock_store.load_dataset({})
    mock_store.clear_faults()


def test_health_locations_and_openapi(seeded_api) -> None:
    health = seeded_api.client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "database": "ok",
        "demo_date": "2026-03-29",
    }

    locations = seeded_api.client.get("/api/v1/locations")
    assert locations.status_code == 200
    assert [(row["slug"], row["capacity"]) for row in locations.json()] == [
        ("mayfair", 120),
        ("soho", 85),
        ("chelsea", 65),
    ]

    openapi = seeded_api.client.get("/openapi.json")
    assert openapi.status_code == 200
    assert "/api/v1/overview" in openapi.json()["paths"]
    assert "/health" in openapi.json()["paths"]
    docs = seeded_api.client.get("/docs")
    assert docs.status_code == 200


def test_overview_defaults_metrics_and_expected_covers(seeded_api) -> None:
    response = seeded_api.client.get("/api/v1/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["demo_date"] == "2026-03-29"
    assert body["business_date"] == "2026-03-28"
    assert body["location"] is None
    assert body["currency"] == "GBP"
    assert body["has_data"] is True
    assert body["freshness"]["is_stale"] is False
    assert body["freshness"]["missing_sources"] == []
    assert body["warnings"] == []
    assert body["report_status"] == "complete"
    assert body["latest_successful_sync"] is not None
    assert len(body["revenue_trend"]) == 14
    assert body["revenue_trend"][-1]["business_date"] == "2026-03-28"
    assert len(body["location_comparison"]) == 3

    yesterday_orders = [
        order
        for order in seeded_api.dataset["toast"]["orders"]
        if order["business_date"] == YESTERDAY.isoformat()
    ]
    expected_net = sum(
        (
            Decimal(order["gross_sales"])
            - Decimal(order["discounts"])
            - sum(
                (Decimal(refund["amount"]) for refund in order["refunds"]),
                Decimal("0"),
            )
            for order in yesterday_orders
        ),
        Decimal("0"),
    )
    expected_covers = sum(order["covers"] for order in yesterday_orders)
    assert Decimal(str(body["metrics"]["net_revenue"])) == expected_net
    assert body["metrics"]["guest_covers"] == expected_covers
    assert Decimal(str(body["revenue_trend"][-1]["net_revenue"])) == expected_net
    assert body["metrics"]["no_show_rate"] is not None
    assert body["metrics"]["revenue_growth_pct"] is not None

    today_reservations = [
        reservation
        for reservation in seeded_api.dataset["opentable"]["reservations"]
        if reservation["business_date"] == DEMO_DATE.isoformat()
        and reservation["status"] != "cancelled"
    ]
    assert body["expected_covers_today"]["total"] == sum(
        reservation["party_size"] for reservation in today_reservations
    )
    assert body["expected_covers_today"]["by_service"] == {
        "lunch": sum(r["party_size"] for r in today_reservations if r["service"] == "lunch"),
        "dinner": sum(r["party_size"] for r in today_reservations if r["service"] == "dinner"),
    }


def test_overview_location_filters(seeded_api) -> None:
    soho = seeded_api.client.get("/api/v1/overview", params={"location": "soho"})
    assert soho.status_code == 200
    soho_body = soho.json()
    assert soho_body["location"] == "soho"
    assert soho_body["metrics"]["no_show_rate"] > 5.0
    assert len(soho_body["location_comparison"]) == 1
    assert soho_body["location_comparison"][0]["location"] == "soho"
    soho_today = [
        row
        for row in seeded_api.dataset["opentable"]["reservations"]
        if row["business_date"] == DEMO_DATE.isoformat()
        and row["status"] != "cancelled"
        and row["location"] == "soho"
    ]
    assert soho_body["expected_covers_today"]["total"] == sum(
        row["party_size"] for row in soho_today
    )

    chelsea = seeded_api.client.get("/api/v1/overview", params={"location": "chelsea"})
    assert chelsea.status_code == 200
    assert chelsea.json()["metrics"]["revenue_growth_pct"] < -15.0

    mayfair = seeded_api.client.get("/api/v1/overview", params={"location": "mayfair"})
    assert mayfair.status_code == 200
    assert mayfair.json()["expected_covers_today"]["by_service"]["dinner"] > 120

    unknown = seeded_api.client.get("/api/v1/overview", params={"location": "leeds"})
    assert unknown.status_code == 404
    assert "leeds" in unknown.json()["detail"]

    bad_date = seeded_api.client.get("/api/v1/overview", params={"business_date": "not-a-date"})
    assert bad_date.status_code == 422


def test_overview_stale_and_today_states(seeded_api) -> None:
    stale = seeded_api.client.get(
        "/api/v1/overview", params={"business_date": STALE_DATE.isoformat()}
    )
    assert stale.status_code == 200
    stale_body = stale.json()
    assert stale_body["freshness"]["is_stale"] is True
    assert stale_body["freshness"]["missing_sources"] == ["google_ads"]
    assert stale_body["warnings"]
    assert stale_body["report_status"] == "incomplete"

    today = seeded_api.client.get(
        "/api/v1/overview", params={"business_date": DEMO_DATE.isoformat()}
    )
    assert today.status_code == 200
    today_body = today.json()
    assert today_body["metrics"]["net_revenue"] is None
    assert today_body["metrics"]["guest_covers"] is None
    assert today_body["metrics"]["avg_spend_per_guest"] is None
    assert today_body["metrics"]["revenue_growth_pct"] is None
    assert today_body["freshness"]["is_stale"] is False
    assert today_body["expected_covers_today"]["total"] > 0


def test_overview_empty_database_returns_na_and_warnings() -> None:
    engine = make_test_engine()
    try:
        with make_api_client(engine) as client:
            response = client.get("/api/v1/overview")
        assert response.status_code == 200
        body = response.json()
        assert body["has_data"] is False
        assert body["metrics"]["net_revenue"] is None
        assert body["metrics"]["avg_spend_per_guest"] is None
        assert body["metrics"]["no_show_rate"] is None
        assert body["metrics"]["revenue_growth_pct"] is None
        assert body["metrics"]["no_shows"] is None
        assert body["expected_covers_today"]["total"] == 0
        assert body["freshness"]["is_stale"] is True
        assert body["freshness"]["missing_sources"] == [
            "toast",
            "opentable",
            "google_ads",
        ]
        assert len(body["warnings"]) == 3
        assert body["report_status"] is None
        assert body["latest_successful_sync"] is None
        assert all(point["net_revenue"] is None for point in body["revenue_trend"])
    finally:
        dispose_test_engine(engine)
