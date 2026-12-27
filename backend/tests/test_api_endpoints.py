from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from app.api.deps import (
    get_db,
    get_pipeline_client_dep,
    get_session_factory_dep,
)
from app.core.config import get_settings
from app.main import create_app
from app.models import Location, Order
from app.seeding.generator import generate_dataset
from app.services.locks import PIPELINE_LOCK_NAME, acquire_lock, release_lock
from fastapi.testclient import TestClient
from mock_providers.app.main import app as mock_app
from mock_providers.app.main import store as mock_store
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from support import (
    DEMO_DATE,
    PROVIDERS,
    REQUIRED_SOURCES,
    dispose_test_engine,
    make_api_client,
    make_test_engine,
    make_test_settings,
    run_pipeline_for,
    source_campaigns,
    source_reservations,
)

YESTERDAY = DEMO_DATE - timedelta(days=1)
PRIOR_WEEK = YESTERDAY - timedelta(days=7)
STALE_DATE = DEMO_DATE - timedelta(days=2)
FUTURE_DATE = DEMO_DATE + timedelta(days=30)


def _expected_net(orders) -> Decimal:
    total = Decimal("0")
    for order in orders:
        total += (
            Decimal(order["gross_sales"])
            - Decimal(order["discounts"])
            - sum((Decimal(refund["amount"]) for refund in order["refunds"]), Decimal("0"))
        )
    return total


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
    client = make_api_client(engine, settings=settings)
    try:
        yield SimpleNamespace(client=client, dataset=dataset, engine=engine)
    finally:
        dispose_test_engine(engine)
        mock_store.load_dataset({})
        mock_store.clear_faults()


@pytest.fixture
def write_api():
    engine = make_test_engine()
    settings = make_test_settings(connector_page_size=25)
    dataset = generate_dataset(DEMO_DATE, days=3)
    mock_store.load_dataset({})
    mock_store.clear_faults()
    mock_http = TestClient(mock_app, base_url="http://mock-providers")
    try:
        assert mock_http.post("/control/dataset", json=dataset).status_code == 200
        application = create_app()

        def override_get_db():
            session = Session(engine, expire_on_commit=False)
            try:
                yield session
            finally:
                session.close()

        application.dependency_overrides[get_db] = override_get_db
        application.dependency_overrides[get_settings] = lambda: settings
        application.dependency_overrides[get_pipeline_client_dep] = lambda: mock_http
        application.dependency_overrides[
            get_session_factory_dep
        ] = lambda: sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
        with TestClient(application) as client:
            yield SimpleNamespace(
                client=client,
                mock_http=mock_http,
                engine=engine,
                settings=settings,
                dataset=dataset,
            )
    finally:
        mock_http.close()
        mock_store.load_dataset({})
        mock_store.clear_faults()
        dispose_test_engine(engine)


def test_api_paths_and_openapi(seeded_api) -> None:
    client = seeded_api.client
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/locations").status_code == 200
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    for path in [
        "/api/v1/overview",
        "/api/v1/locations",
        "/api/v1/revenue",
        "/api/v1/reservations",
        "/api/v1/marketing",
        "/api/v1/reports/daily",
        "/api/v1/alerts",
        "/api/v1/integrations",
        "/api/v1/jobs/status",
        "/api/v1/sync-runs",
    ]:
        assert path in paths
    assert "/api/v1/reports/generate" in paths
    assert "/api/v1/sync-runs" in paths and "post" in paths["/api/v1/sync-runs"]
    assert "/api/v1/reports/generate" in paths and "post" in paths["/api/v1/reports/generate"]
    assert (
        "/api/v1/alerts/{alert_id}/acknowledge" in paths
        and "post" in paths["/api/v1/alerts/{alert_id}/acknowledge"]
    )
    docs = client.get("/docs")
    assert docs.status_code == 200


def test_revenue_metrics_match_source_data(seeded_api) -> None:
    client = seeded_api.client
    dataset = seeded_api.dataset
    yesterday_orders = [
        order
        for order in dataset["toast"]["orders"]
        if order["business_date"] == YESTERDAY.isoformat()
    ]
    expected_net = _expected_net(yesterday_orders)
    expected_covers = sum(order["covers"] for order in yesterday_orders)
    expected_food = sum((Decimal(order["food_sales"]) for order in yesterday_orders), Decimal("0"))
    expected_beverage = sum(
        (Decimal(order["beverage_sales"]) for order in yesterday_orders), Decimal("0")
    )

    response = client.get("/api/v1/revenue", params={"business_date": YESTERDAY.isoformat()})
    assert response.status_code == 200
    body = response.json()
    assert body["business_date"] == YESTERDAY.isoformat()
    assert body["currency"] == "GBP"
    assert body["has_data"] is True
    assert Decimal(str(body["summary"]["net_revenue"])) == expected_net
    assert Decimal(str(body["summary"]["food_sales"])) == expected_food
    assert Decimal(str(body["summary"]["beverage_sales"])) == expected_beverage
    assert body["summary"]["completed_orders"] == len(yesterday_orders)
    assert body["summary"]["covers"] == expected_covers

    hourly_net = sum(
        Decimal(str(row["net_revenue"]))
        for row in body["hourly"]
        if row["net_revenue"] is not None
    )
    assert hourly_net == expected_net
    hourly_orders = sum(row["orders"] for row in body["hourly"])
    assert hourly_orders == len(yesterday_orders)
    hourly_food = sum(
        (
            Decimal(str(row["food_sales"]))
            for row in body["hourly"]
            if row["food_sales"] is not None
        ),
        Decimal("0"),
    )
    hourly_beverage = sum(
        (
            Decimal(str(row["beverage_sales"]))
            for row in body["hourly"]
            if row["beverage_sales"] is not None
        ),
        Decimal("0"),
    )
    assert hourly_food == expected_food
    assert hourly_beverage == expected_beverage

    service_net = sum(
        Decimal(str(item["net_revenue"])) for item in body["service_split"]
    )
    service_food = sum(
        (
            Decimal(str(item["food_sales"]))
            for item in body["service_split"]
            if item["food_sales"] is not None
        ),
        Decimal("0"),
    )
    service_beverage = sum(
        (
            Decimal(str(item["beverage_sales"]))
            for item in body["service_split"]
            if item["beverage_sales"] is not None
        ),
        Decimal("0"),
    )
    service_covers = sum(item["covers"] or 0 for item in body["service_split"])
    assert service_net == expected_net
    assert service_food == expected_food
    assert service_beverage == expected_beverage
    assert service_covers == expected_covers

    location_net = sum(
        Decimal(str(item["net_revenue"])) for item in body["location_breakdown"]
    )
    location_food = sum(
        (
            Decimal(str(item["food_sales"]))
            for item in body["location_breakdown"]
            if item["food_sales"] is not None
        ),
        Decimal("0"),
    )
    location_beverage = sum(
        (
            Decimal(str(item["beverage_sales"]))
            for item in body["location_breakdown"]
            if item["beverage_sales"] is not None
        ),
        Decimal("0"),
    )
    assert location_net == expected_net
    assert location_food == expected_food
    assert location_beverage == expected_beverage

    soho_orders = [o for o in yesterday_orders if o["location"] == "soho"]
    soho_response = client.get(
        "/api/v1/revenue",
        params={"business_date": YESTERDAY.isoformat(), "location": "soho"},
    )
    assert soho_response.status_code == 200
    soho_body = soho_response.json()
    assert soho_body["location"] == "soho"
    assert Decimal(str(soho_body["summary"]["net_revenue"])) == _expected_net(soho_orders)

    unknown = client.get(
        "/api/v1/revenue", params={"business_date": YESTERDAY.isoformat(), "location": "leeds"}
    )
    assert unknown.status_code == 404
    assert "leeds" in unknown.json()["detail"]

    today = client.get("/api/v1/revenue", params={"business_date": DEMO_DATE.isoformat()})
    assert today.status_code == 200
    assert today.json()["summary"]["net_revenue"] is None
    assert today.json()["summary"]["food_sales"] is None
    assert today.json()["summary"]["beverage_sales"] is None

    bad_date = client.get("/api/v1/revenue", params={"business_date": "not-a-date"})
    assert bad_date.status_code == 422


def test_reservations_match_source_data(seeded_api) -> None:
    client = seeded_api.client
    dataset = seeded_api.dataset
    yesterday_reservations = [
        reservation
        for reservation in source_reservations(dataset)
        if reservation["business_date"] == YESTERDAY.isoformat()
    ]
    expected_no_shows = sum(1 for r in yesterday_reservations if r["status"] == "no_show")
    eligible = sum(
        1 for r in yesterday_reservations if r["status"] in ("seated", "no_show")
    )
    expected_no_show_rate = (
        round((Decimal(expected_no_shows) / Decimal(eligible)) * Decimal(100), 2)
        if eligible
        else None
    )

    response = client.get(
        "/api/v1/reservations", params={"business_date": YESTERDAY.isoformat()}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_reservations"] == len(yesterday_reservations)
    assert body["summary"]["total_covers"] == sum(r["party_size"] for r in yesterday_reservations)
    assert body["summary"]["expected_covers"] == sum(
        r["party_size"] for r in yesterday_reservations if r["status"] != "cancelled"
    )
    assert body["summary"]["no_shows"] == expected_no_shows
    expected_no_show_rate_body = (
        float(expected_no_show_rate) if expected_no_show_rate is not None else None
    )
    assert body["summary"]["no_show_rate"] == expected_no_show_rate_body
    assert body["summary"]["eligible_reservations"] == eligible

    status_counts = {item["status"]: item["reservations"] for item in body["statuses"]}
    for status in {"seated", "no_show", "cancelled", "confirmed"}:
        expected = sum(1 for r in yesterday_reservations if r["status"] == status)
        assert status_counts.get(status, 0) == expected

    source_counts = {item["source"]: item["reservations"] for item in body["sources"]}
    for source in {"website", "phone", "partner", "walk_in", "resy_app"}:
        expected = sum(1 for r in yesterday_reservations if r["source"] == source)
        assert source_counts.get(source, 0) == expected

    slots = body["time_slots"]
    assert slots == sorted(slots, key=lambda slot: slot["time_slot"])
    assert sum(slot["reservations"] for slot in slots) == len(yesterday_reservations)

    soho_reservations = [r for r in yesterday_reservations if r["location"] == "soho"]
    soho_response = client.get(
        "/api/v1/reservations",
        params={"business_date": YESTERDAY.isoformat(), "location": "soho"},
    )
    assert soho_response.status_code == 200
    assert soho_response.json()["summary"]["total_reservations"] == len(soho_reservations)

    unknown = client.get(
        "/api/v1/reservations",
        params={"business_date": YESTERDAY.isoformat(), "location": "leeds"},
    )
    assert unknown.status_code == 404

    empty = client.get("/api/v1/reservations", params={"business_date": FUTURE_DATE.isoformat()})
    assert empty.status_code == 200
    empty_body = empty.json()
    assert empty_body["summary"]["total_reservations"] == 0
    assert empty_body["summary"]["no_show_rate"] is None
    assert empty_body["has_data"] is False


def test_marketing_match_source_data(seeded_api) -> None:
    client = seeded_api.client
    dataset = seeded_api.dataset
    yesterday_ads = [
        ad
        for ad in source_campaigns(dataset)
        if ad["business_date"] == YESTERDAY.isoformat()
    ]
    expected_spend = sum(Decimal(ad["spend"]) for ad in yesterday_ads)
    expected_attributed = sum(Decimal(ad["attributed_revenue"]) for ad in yesterday_ads)
    expected_impressions = sum(ad["impressions"] for ad in yesterday_ads)
    expected_clicks = sum(ad["clicks"] for ad in yesterday_ads)
    expected_roas = (
        (expected_attributed / expected_spend).quantize(Decimal("0.0001"))
        if expected_spend > 0
        else None
    )

    response = client.get("/api/v1/marketing", params={"business_date": YESTERDAY.isoformat()})
    assert response.status_code == 200
    body = response.json()
    assert Decimal(str(body["summary"]["spend"])) == expected_spend
    assert Decimal(str(body["summary"]["attributed_revenue"])) == expected_attributed
    assert body["summary"]["impressions"] == expected_impressions
    assert body["summary"]["clicks"] == expected_clicks
    if expected_roas is not None:
        assert Decimal(str(body["summary"]["roas"])) == expected_roas
    else:
        assert body["summary"]["roas"] is None
    expected_campaign_ids = {ad["campaign_id"] for ad in yesterday_ads}
    campaign_ids = {campaign["campaign_id"] for campaign in body["campaigns"]}
    assert campaign_ids == expected_campaign_ids

    soho_ads = [ad for ad in yesterday_ads if ad["location"] == "soho"]
    soho_response = client.get(
        "/api/v1/marketing",
        params={"business_date": YESTERDAY.isoformat(), "location": "soho"},
    )
    assert soho_response.status_code == 200
    assert Decimal(
        str(soho_response.json()["summary"]["spend"])
    ) == sum(Decimal(ad["spend"]) for ad in soho_ads)

    unknown = client.get(
        "/api/v1/marketing",
        params={"business_date": YESTERDAY.isoformat(), "location": "leeds"},
    )
    assert unknown.status_code == 404

    empty = client.get("/api/v1/marketing", params={"business_date": FUTURE_DATE.isoformat()})
    assert empty.status_code == 200
    empty_body = empty.json()
    assert Decimal(str(empty_body["summary"]["spend"])) == Decimal("0")
    assert empty_body["summary"]["roas"] is None
    assert empty_body["has_data"] is False


def test_daily_report_generation_and_refresh(seeded_api) -> None:
    client = seeded_api.client

    complete = client.get(
        "/api/v1/reports/daily", params={"business_date": YESTERDAY.isoformat()}
    )
    assert complete.status_code == 200
    complete_body = complete.json()
    assert complete_body["status"] == "complete"
    assert complete_body["missing_sources"] == []
    statements = {statement["metric_key"]: statement for statement in complete_body["statements"]}
    assert "group_net_revenue" in statements
    assert "group_revenue_growth" in statements
    assert "same weekday last week" in statements["group_revenue_growth"]["text"]
    for location in ("mayfair", "soho", "chelsea"):
        assert f"location_{location}_net_revenue" in statements
        assert f"location_{location}_revenue_growth" in statements
    assert Decimal(statements["data_freshness"]["metric_value"]) == Decimal("5")
    assert statements["data_freshness"]["metric_unit"] == "sources"
    expected_covers = sum(
        int(reservation["party_size"])
        for reservation in source_reservations(seeded_api.dataset)
        if reservation["business_date"] == DEMO_DATE.isoformat()
        and reservation["status"] != "cancelled"
    )
    assert Decimal(statements["expected_covers"]["metric_value"]) == Decimal(expected_covers)
    assert Decimal(statements["alerts_summary"]["metric_value"]) == Decimal("3")
    assert "alert_revenue_decline_chelsea" in statements
    assert "action_revenue_decline_chelsea" in statements
    assert "alert_high_no_show_rate_soho" in statements
    assert "action_marketing_inefficiency_chelsea" in statements
    assert "Observed" in statements["alert_high_no_show_rate_soho"]["text"]
    assert "threshold" in statements["alert_high_no_show_rate_soho"]["text"]

    # Mayfair is over capacity today, which this morning's briefing must raise.
    assert Decimal(statements["upcoming_reservation_pressure_mayfair"]["metric_value"]) > 120
    assert "action_reservation_pressure_mayfair" in statements

    stale = client.get(
        "/api/v1/reports/daily", params={"business_date": STALE_DATE.isoformat()}
    )
    assert stale.status_code == 200
    assert stale.json()["status"] == "incomplete"
    assert stale.json()["missing_sources"] == ["google_ads"]
    stale_statements = {
        statement["metric_key"]: statement for statement in stale.json()["statements"]
    }
    assert "missing_source_google_ads" in stale_statements
    assert "alert_integration_failure_google_ads" in stale_statements
    assert "action_integration_failure_google_ads" in stale_statements
    assert Decimal(stale_statements["data_freshness"]["metric_value"]) == Decimal("4")

    missing = client.get(
        "/api/v1/reports/daily", params={"business_date": FUTURE_DATE.isoformat()}
    )
    assert missing.status_code == 404

    generated = client.post(
        "/api/v1/reports/generate", params={"business_date": FUTURE_DATE.isoformat()}
    )
    assert generated.status_code == 200
    assert generated.json()["status"] == "incomplete"
    assert generated.json()["missing_sources"] == REQUIRED_SOURCES
    future_statements = {
        statement["metric_key"]: statement for statement in generated.json()["statements"]
    }
    assert "action_none" in future_statements
    assert "alerts_summary" in future_statements
    assert Decimal(future_statements["alerts_summary"]["metric_value"]) == Decimal("0")
    assert future_statements["expected_covers"]["metric_value"] is None
    assert "N/A" in future_statements["expected_covers"]["text"]
    report_id = generated.json()["id"]
    statement_count = len(generated.json()["statements"])

    regenerated = client.post(
        "/api/v1/reports/generate", params={"business_date": FUTURE_DATE.isoformat()}
    )
    assert regenerated.status_code == 200
    assert regenerated.json()["id"] == report_id
    assert len(regenerated.json()["statements"]) == statement_count

    fetched = client.get(
        "/api/v1/reports/daily", params={"business_date": FUTURE_DATE.isoformat()}
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == report_id


def test_alerts_filters_and_acknowledgement(seeded_api) -> None:
    client = seeded_api.client

    yesterday_alerts = client.get(
        "/api/v1/alerts", params={"business_date": YESTERDAY.isoformat()}
    )
    assert yesterday_alerts.status_code == 200
    yesterday_body = yesterday_alerts.json()
    rule_keys = {alert["rule_key"] for alert in yesterday_body}
    assert "high_no_show_rate" in rule_keys
    assert "revenue_decline" in rule_keys
    assert "marketing_inefficiency" in rule_keys

    soho_alerts = client.get(
        "/api/v1/alerts",
        params={"business_date": YESTERDAY.isoformat(), "location": "soho"},
    )
    assert soho_alerts.status_code == 200
    assert all(alert["scope_key"] == "soho" for alert in soho_alerts.json())
    assert any(
        alert["rule_key"] == "high_no_show_rate" for alert in soho_alerts.json()
    )

    warning_alerts = client.get(
        "/api/v1/alerts",
        params={"business_date": YESTERDAY.isoformat(), "severity": "warning"},
    )
    assert warning_alerts.status_code == 200
    assert all(alert["severity"] == "warning" for alert in warning_alerts.json())

    unacknowledged = client.get(
        "/api/v1/alerts",
        params={"business_date": YESTERDAY.isoformat(), "acknowledged": "false"},
    )
    assert unacknowledged.status_code == 200
    assert all(alert["acknowledged"] is False for alert in unacknowledged.json())

    soho_alert = next(
        alert
        for alert in yesterday_body
        if alert["rule_key"] == "high_no_show_rate" and alert["scope_key"] == "soho"
    )
    first_ack = client.post(f"/api/v1/alerts/{soho_alert['id']}/acknowledge")
    assert first_ack.status_code == 200
    assert first_ack.json()["acknowledged"] is True
    acknowledged_at = first_ack.json()["acknowledged_at"]

    second_ack = client.post(f"/api/v1/alerts/{soho_alert['id']}/acknowledge")
    assert second_ack.status_code == 200
    assert second_ack.json()["acknowledged_at"] == acknowledged_at

    acknowledged = client.get(
        "/api/v1/alerts",
        params={"business_date": YESTERDAY.isoformat(), "acknowledged": "true"},
    )
    assert any(alert["id"] == soho_alert["id"] for alert in acknowledged.json())
    still_unacknowledged = client.get(
        "/api/v1/alerts",
        params={"business_date": YESTERDAY.isoformat(), "acknowledged": "false"},
    )
    assert not any(
        alert["id"] == soho_alert["id"] for alert in still_unacknowledged.json()
    )

    unknown = client.post("/api/v1/alerts/999999/acknowledge")
    assert unknown.status_code == 404

    stale_alerts = client.get(
        "/api/v1/alerts", params={"business_date": STALE_DATE.isoformat()}
    )
    assert stale_alerts.status_code == 200
    assert any(
        alert["rule_key"] == "integration_failure"
        and alert["scope_key"] == "google_ads"
        for alert in stale_alerts.json()
    )
    stale_location_filtered = client.get(
        "/api/v1/alerts",
        params={"business_date": STALE_DATE.isoformat(), "location": "soho"},
    )
    assert stale_location_filtered.status_code == 200
    assert not any(
        alert["rule_key"] == "integration_failure"
        for alert in stale_location_filtered.json()
    )


def test_revenue_keeps_legacy_food_and_beverage_unknown(write_api) -> None:
    with Session(write_api.engine) as session:
        mayfair_id = session.scalar(select(Location.id).where(Location.slug == "mayfair"))
        assert mayfair_id is not None
        session.add(
            Order(
                provider="toast",
                external_id="legacy-api-order",
                location_id=mayfair_id,
                business_date=YESTERDAY,
                placed_at=datetime(2026, 3, 28, 12, 0, tzinfo=UTC),
                service="lunch",
                covers=2,
                gross_sales=Decimal("100.00"),
                discounts=Decimal("0.00"),
                tax=Decimal("20.00"),
                tips=Decimal("0.00"),
                status="completed",
            )
        )
        session.commit()

    response = write_api.client.get(
        "/api/v1/revenue", params={"business_date": YESTERDAY.isoformat()}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["has_data"] is True
    assert Decimal(str(body["summary"]["gross_sales"])) == Decimal("100.00")
    assert body["summary"]["food_sales"] is None
    assert body["summary"]["beverage_sales"] is None

    lunch = next(item for item in body["service_split"] if item["service"] == "lunch")
    assert lunch["food_sales"] is None
    assert lunch["beverage_sales"] is None
    assert body["hourly"][12]["orders"] == 1
    assert body["hourly"][12]["food_sales"] is None
    assert body["hourly"][12]["beverage_sales"] is None
    mayfair = next(item for item in body["location_breakdown"] if item["location"] == "mayfair")
    assert mayfair["food_sales"] is None
    assert mayfair["beverage_sales"] is None


def test_revenue_hourly_uses_london_local_time_across_dst(write_api) -> None:
    with Session(write_api.engine) as session:
        mayfair_id = session.scalar(select(Location.id).where(Location.slug == "mayfair"))
        assert mayfair_id is not None
        for external_id, placed_at, gross in [
            ("dst-before-jump", datetime(2026, 3, 29, 0, 30, tzinfo=UTC), "10.00"),
            ("dst-after-jump", datetime(2026, 3, 29, 1, 30, tzinfo=UTC), "20.00"),
        ]:
            gross_decimal = Decimal(gross)
            session.add(
                Order(
                    provider="toast",
                    external_id=external_id,
                    location_id=mayfair_id,
                    business_date=DEMO_DATE,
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
        session.commit()

    response = write_api.client.get(
        "/api/v1/revenue", params={"business_date": DEMO_DATE.isoformat()}
    )
    assert response.status_code == 200
    hourly = {row["hour"]: row for row in response.json()["hourly"]}
    assert hourly[0]["orders"] == 1
    assert Decimal(str(hourly[0]["net_revenue"])) == Decimal("10.00")
    assert hourly[1]["orders"] == 0
    assert hourly[1]["net_revenue"] is None
    assert hourly[2]["orders"] == 1
    assert Decimal(str(hourly[2]["net_revenue"])) == Decimal("20.00")
    assert Decimal(str(hourly[2]["food_sales"])) == Decimal("10.00")
    assert Decimal(str(hourly[2]["beverage_sales"])) == Decimal("10.00")


def test_sync_run_releases_preacquired_lock_once(write_api, monkeypatch) -> None:
    from app.api.routes import sync_runs as sync_runs_module
    from app.pipelines import runner as runner_module

    client = write_api.client
    engine = write_api.engine
    calls: list[tuple[str, str]] = []
    real_release_lock = sync_runs_module.release_lock

    def spy_release_lock(bind, name, owner):
        calls.append((name, owner))
        return real_release_lock(bind, name, owner)

    monkeypatch.setattr(sync_runs_module, "release_lock", spy_release_lock)
    monkeypatch.setattr(runner_module, "release_lock", spy_release_lock)

    response = client.post(
        "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
    )
    assert response.status_code == 202
    run_group_id = response.json()["run_group_id"]
    assert calls == [(PIPELINE_LOCK_NAME, run_group_id)]

    probe = acquire_lock(engine, PIPELINE_LOCK_NAME, "probe-owner", 600)
    try:
        assert probe is True
    finally:
        if probe:
            release_lock(engine, PIPELINE_LOCK_NAME, "probe-owner")


def test_sync_run_success_visible_through_api(write_api) -> None:
    client = write_api.client
    response = client.post(
        "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
    )
    assert response.status_code == 202
    body = response.json()
    run_group_id = body["run_group_id"]
    assert body["business_date"] == YESTERDAY.isoformat()
    assert body["status"] == "accepted"
    assert body["providers"] == PROVIDERS

    runs = client.get("/api/v1/sync-runs", params={"run_group_id": run_group_id}).json()
    assert len(runs) == len(PROVIDERS)
    assert {run["provider"] for run in runs} == set(PROVIDERS)
    assert all(run["status"] == "success" for run in runs)
    assert all(run["records_upserted"] > 0 for run in runs)
    # Without an offset, browsers would read these as local time.
    assert all(datetime.fromisoformat(run["started_at"]).tzinfo is not None for run in runs)

    overview = client.get(
        "/api/v1/overview", params={"business_date": YESTERDAY.isoformat()}
    ).json()
    assert overview["report_status"] == "complete"

    integrations = client.get(
        "/api/v1/integrations", params={"business_date": YESTERDAY.isoformat()}
    ).json()
    assert integrations["missing_sources"] == []
    assert all(provider["latest_status"] == "success" for provider in integrations["providers"])


def test_sync_run_failure_visible_through_api(write_api) -> None:
    client = write_api.client
    mock_http = write_api.mock_http
    assert (
        mock_http.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    try:
        response = client.post(
            "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
        )
        assert response.status_code == 202
        run_group_id = response.json()["run_group_id"]

        runs = client.get(
            "/api/v1/sync-runs", params={"run_group_id": run_group_id}
        ).json()
        providers = {run["provider"]: run for run in runs}
        assert providers["toast"]["status"] == "success"
        assert providers["opentable"]["status"] == "success"
        assert providers["google_ads"]["status"] == "failed"
        assert providers["google_ads"]["error_message"] is not None
        assert providers["google_ads"]["attempts"] == 3

        overview = client.get(
            "/api/v1/overview", params={"business_date": YESTERDAY.isoformat()}
        ).json()
        assert overview["report_status"] == "incomplete"
        assert overview["freshness"]["missing_sources"] == ["google_ads"]
        assert overview["freshness"]["is_stale"] is True

        integrations = client.get(
            "/api/v1/integrations", params={"business_date": YESTERDAY.isoformat()}
        ).json()
        assert integrations["missing_sources"] == ["google_ads"]
        google_integration = next(
            provider
            for provider in integrations["providers"]
            if provider["provider"] == "google_ads"
        )
        assert google_integration["latest_status"] == "failed"
        assert google_integration["data_warning"] is not None
    finally:
        assert mock_http.delete("/control/faults").status_code == 200


def test_sync_run_returns_409_when_busy(write_api) -> None:
    client = write_api.client
    engine = write_api.engine
    acquired = acquire_lock(engine, PIPELINE_LOCK_NAME, "busy-owner", 600)
    try:
        assert acquired is True
        response = client.post(
            "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
        )
        assert response.status_code == 409
        assert "already in progress" in response.json()["detail"]
    finally:
        release_lock(engine, PIPELINE_LOCK_NAME, "busy-owner")

    runs = client.get(
        "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
    ).json()
    assert runs == []

    bad_date = client.post(
        "/api/v1/sync-runs", params={"business_date": "not-a-date"}
    )
    assert bad_date.status_code == 422


def test_one_nightly_run_gives_the_briefing_todays_covers(write_api) -> None:
    """The scheduler only processes yesterday; today's demand must still be there."""
    assert (
        write_api.client.post(
            "/api/v1/sync-runs", params={"business_date": YESTERDAY.isoformat()}
        ).status_code
        == 202
    )
    report = write_api.client.get("/api/v1/reports/daily").json()
    statements = {row["metric_key"]: row for row in report["statements"]}
    expected = sum(
        row["party_size"]
        for row in source_reservations(write_api.dataset)
        if row["business_date"] == DEMO_DATE.isoformat() and row["status"] != "cancelled"
    )
    assert Decimal(statements["expected_covers"]["metric_value"]) == expected
    assert "action_reservation_pressure_mayfair" in statements


def test_briefing_drops_the_replay_action_once_a_source_recovers(write_api) -> None:
    client = write_api.client
    params = {"business_date": YESTERDAY.isoformat()}
    write_api.mock_http.post(
        "/control/faults", json={"provider": "google_ads", "status_code": 500}
    )
    client.post("/api/v1/sync-runs", params=params)
    failed = client.get("/api/v1/reports/daily", params=params).json()
    assert "action_integration_failure_google_ads" in {
        row["metric_key"] for row in failed["statements"]
    }

    write_api.mock_http.delete("/control/faults")
    client.post("/api/v1/sync-runs", params=params)
    healed = client.get("/api/v1/reports/daily", params=params).json()
    statements = {row["metric_key"]: row["text"] for row in healed["statements"]}
    assert healed["status"] == "complete"
    assert "Since recovered." in statements["alert_integration_failure_google_ads"]
    assert "action_integration_failure_google_ads" not in statements
