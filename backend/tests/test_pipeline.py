from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from types import SimpleNamespace

import pytest
from app.core.time import ensure_utc
from app.models import (
    AdPerformance,
    Alert,
    DailyReport,
    DailyReportStatement,
    Location,
    Order,
    PipelineLock,
    Refund,
    Reservation,
    SyncRun,
)
from app.pipelines.replay import find_unresolved_failures
from app.pipelines.runner import PipelineBusyError
from app.seeding.generator import generate_dataset
from app.services.freshness import sync_freshness
from app.services.locks import (
    ABANDONED_RUN_ERROR,
    INTERRUPTED_RUN_ERROR,
    PIPELINE_LOCK_NAME,
    acquire_lock,
    release_lock,
)
from app.services.metrics import ads_for_date
from app.services.overview import build_overview
from fastapi.testclient import TestClient
from mock_providers.app.main import app as mock_app
from mock_providers.app.main import store as mock_store
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from support import (
    DEMO_DATE,
    dispose_test_engine,
    make_test_engine,
    make_test_settings,
    run_pipeline_for,
)

YESTERDAY = DEMO_DATE - timedelta(days=1)
FAULT_DATE = DEMO_DATE - timedelta(days=7)


def _tiny_dataset() -> dict:
    return {
        "toast": {
            "orders": [
                {
                    "id": "o-1",
                    "location": "soho",
                    "business_date": "2026-03-28",
                    "placed_at": "2026-03-28T12:15:00Z",
                    "service": "lunch",
                    "covers": 4,
                    "gross_sales": "100.00",
                    "food_sales": "70.00",
                    "beverage_sales": "30.00",
                    "discounts": "10.00",
                    "tax": "20.00",
                    "tips": "5.00",
                    "status": "completed",
                    "currency": "GBP",
                    "refunds": [
                        {
                            "refund_id": "re-1",
                            "amount": "25.00",
                            "created_at": "2026-03-29T10:00:00Z",
                        }
                    ],
                }
            ]
        },
        "opentable": {
            "reservations": [
                {
                    "id": "ot-1",
                    "location": "mayfair",
                    "business_date": "2026-03-28",
                    "reservation_time": "2026-03-28T19:00:00Z",
                    "service": "dinner",
                    "party_size": 4,
                    "status": "seated",
                    "source": "website",
                }
            ]
        },
        "google_ads": {
            "campaigns": [
                {
                    "campaign_id": "gads-chelsea-search",
                    "campaign_name": "Chelsea Search",
                    "location": "chelsea",
                    "business_date": "2026-03-28",
                    "impressions": 1000,
                    "clicks": 50,
                    "spend": "100.00",
                    "attributed_revenue": "250.00",
                    "currency": "GBP",
                }
            ]
        },
    }


def _order_net(order: dict) -> Decimal:
    refunds = sum((Decimal(refund["amount"]) for refund in order["refunds"]), Decimal("0"))
    return Decimal(order["gross_sales"]) - Decimal(order["discounts"]) - refunds


@pytest.fixture(scope="module")
def backfilled():
    engine = make_test_engine()
    settings = make_test_settings(connector_page_size=25)
    dataset = generate_dataset(DEMO_DATE, days=14)
    mock_store.load_dataset({})
    mock_store.clear_faults()
    with TestClient(mock_app, base_url="http://mock-providers") as client:
        assert client.post("/control/dataset", json=dataset).status_code == 200
        start = DEMO_DATE - timedelta(days=14)
        run_dates = [start + timedelta(days=offset) for offset in range(14)]
        run_dates.append(DEMO_DATE)
        results = {}
        for day in run_dates:
            injected = day == FAULT_DATE
            if injected:
                assert (
                    client.post(
                        "/control/faults",
                        json={"provider": "google_ads", "status_code": 500},
                    ).status_code
                    == 200
                )
            try:
                results[day] = run_pipeline_for(engine, client, settings, day)
            finally:
                if injected:
                    assert client.delete("/control/faults").status_code == 200
        env = SimpleNamespace(
            engine=engine,
            settings=settings,
            dataset=dataset,
            results=results,
            start=start,
        )
        yield env
    dispose_test_engine(engine)
    mock_store.load_dataset({})
    mock_store.clear_faults()


def test_backfill_syncs_all_dates_and_records_one_failed_run(backfilled) -> None:
    session = Session(backfilled.engine)
    try:
        start = backfilled.start
        expected_dates = [start + timedelta(days=offset) for offset in range(14)]
        expected_dates.append(DEMO_DATE)
        assert len(backfilled.results) == 15

        for day, result in backfilled.results.items():
            assert result.business_date == day
            if day == FAULT_DATE:
                assert result.provider_statuses == {
                    "toast": "success",
                    "opentable": "success",
                    "google_ads": "failed",
                }
                assert result.report_status == "incomplete"
                assert result.missing_sources == ["google_ads"]
            else:
                assert result.provider_statuses == {
                    "toast": "success",
                    "opentable": "success",
                    "google_ads": "success",
                }
                assert result.report_status == "complete"
                assert result.missing_sources == []

        failed_runs = list(session.scalars(select(SyncRun).where(SyncRun.status == "failed")))
        assert len(failed_runs) == 1
        failed = failed_runs[0]
        assert failed.provider == "google_ads"
        assert failed.business_date == FAULT_DATE
        assert failed.attempts == 3
        assert "HTTP 500 after 3 attempts" in (failed.error_message or "")

        incomplete = session.scalar(
            select(DailyReport).where(DailyReport.business_date == FAULT_DATE)
        )
        assert incomplete is not None
        assert incomplete.status == "incomplete"
        assert incomplete.missing_sources == ["google_ads"]
        assert incomplete.successful_sources == ["opentable", "toast"]

        statement_keys = {statement.metric_key for statement in incomplete.statements}
        assert "missing_source_google_ads" in statement_keys

        yesterday_report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == YESTERDAY)
        )
        assert yesterday_report is not None
        assert yesterday_report.status == "complete"
        assert yesterday_report.missing_sources == []
        for statement in yesterday_report.statements:
            assert isinstance(statement, DailyReportStatement)
            assert statement.metric_key
            assert statement.text
        revenue_statement = next(
            statement
            for statement in yesterday_report.statements
            if statement.metric_key == "group_net_revenue"
        )
        expected_net = sum(
            (
                _order_net(order)
                for order in backfilled.dataset["toast"]["orders"]
                if order["business_date"] == YESTERDAY.isoformat()
            ),
            Decimal("0"),
        )
        assert revenue_statement.metric_value == expected_net
        assert revenue_statement.metric_unit == "GBP"

        assert session.scalar(select(func.count(Order.id))) == len(
            backfilled.dataset["toast"]["orders"]
        )
        assert session.scalar(select(func.count(Reservation.id))) == len(
            backfilled.dataset["opentable"]["reservations"]
        )
        successful_campaigns = [
            campaign
            for campaign in backfilled.dataset["google_ads"]["campaigns"]
            if campaign["business_date"] != FAULT_DATE.isoformat()
        ]
        assert session.scalar(select(func.count(AdPerformance.id))) == len(successful_campaigns)
        assert session.scalar(select(func.count(PipelineLock.name))) == 0
    finally:
        session.close()


def test_demo_data_alerts_and_overview_rules(backfilled) -> None:
    session = Session(backfilled.engine)
    try:
        soho_alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == "high_no_show_rate",
                Alert.scope_key == "soho",
                Alert.business_date == YESTERDAY,
            )
        )
        assert soho_alert is not None
        assert Decimal(str(soho_alert.observed_value)) > Decimal("5.0")
        assert soho_alert.threshold == Decimal("5.0000")

        chelsea_alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == "revenue_decline",
                Alert.scope_key == "chelsea",
                Alert.business_date == YESTERDAY,
            )
        )
        assert chelsea_alert is not None
        assert Decimal(str(chelsea_alert.observed_value)) < Decimal("-15.0")
        assert chelsea_alert.location_id is not None

        marketing_alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == "marketing_inefficiency",
                Alert.scope_key == "chelsea",
                Alert.business_date == YESTERDAY,
            )
        )
        assert marketing_alert is not None
        assert Decimal(str(marketing_alert.observed_value)) < Decimal("2.0")

        pressure_alerts = list(
            session.scalars(
                select(Alert).where(
                    Alert.rule_key == "reservation_pressure",
                    Alert.scope_key == "mayfair",
                    Alert.business_date == DEMO_DATE,
                )
            )
        )
        assert len(pressure_alerts) == 1
        pressure = pressure_alerts[0]
        assert Decimal(str(pressure.observed_value)) > Decimal("120")
        assert pressure.threshold == Decimal("120.0000")
        assert "dinner" in pressure.explanation

        integration_alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == "integration_failure",
                Alert.scope_key == "google_ads",
                Alert.business_date == FAULT_DATE,
            )
        )
        assert integration_alert is not None

        soho_overview = build_overview(
            session, YESTERDAY, location_slug="soho", settings=backfilled.settings
        )
        assert soho_overview.metrics.no_show_rate is not None
        assert soho_overview.metrics.no_show_rate > 5.0
        assert len(soho_overview.location_comparison) == 1
        assert soho_overview.location_comparison[0].location == "soho"

        chelsea_overview = build_overview(
            session, YESTERDAY, location_slug="chelsea", settings=backfilled.settings
        )
        assert chelsea_overview.metrics.revenue_growth_pct is not None
        assert chelsea_overview.metrics.revenue_growth_pct < -15.0

        mayfair_today = build_overview(
            session, DEMO_DATE, location_slug="mayfair", settings=backfilled.settings
        )
        assert mayfair_today.expected_covers_today.by_service["dinner"] > 120
        assert mayfair_today.expected_covers_today.by_service["lunch"] <= 120

        # Group revenue and covers are summed from orders.
        group_overview = build_overview(session, YESTERDAY, settings=backfilled.settings)
        expected_net = sum(
            (
                _order_net(order)
                for order in backfilled.dataset["toast"]["orders"]
                if order["business_date"] == YESTERDAY.isoformat()
            ),
            Decimal("0"),
        )
        expected_covers = sum(
            order["covers"]
            for order in backfilled.dataset["toast"]["orders"]
            if order["business_date"] == YESTERDAY.isoformat()
        )
        assert group_overview.metrics.net_revenue == expected_net
        assert group_overview.metrics.guest_covers == expected_covers
        expected_avg = (expected_net / Decimal(expected_covers)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        assert group_overview.metrics.avg_spend_per_guest == expected_avg
        assert group_overview.metrics.revenue_growth_pct is not None

        # Group no-show rate uses summed numerator and denominator, not average of locations.
        raw_reservations = list(
            session.scalars(select(Reservation).where(Reservation.business_date == YESTERDAY))
        )
        eligible = sum(1 for row in raw_reservations if row.status in ("seated", "no_show"))
        no_shows = sum(1 for row in raw_reservations if row.status == "no_show")
        expected_rate = round(no_shows / eligible * 100, 2)
        assert group_overview.metrics.no_show_rate == expected_rate
        assert group_overview.metrics.no_shows == no_shows
        assert group_overview.metrics.eligible_reservations == eligible
        location_rates = [
            row.no_show_rate
            for row in group_overview.location_comparison
            if row.no_show_rate is not None
        ]
        if len(location_rates) > 1:
            simple_average = round(sum(location_rates) / len(location_rates), 2)
            assert group_overview.metrics.no_show_rate != simple_average

        # Group ROAS uses summed attributed revenue over summed spend.
        group_ads = ads_for_date(session, YESTERDAY)
        raw_ads = [
            row
            for row in backfilled.dataset["google_ads"]["campaigns"]
            if row["business_date"] == YESTERDAY.isoformat()
        ]
        raw_spend = sum((Decimal(row["spend"]) for row in raw_ads), Decimal("0"))
        raw_attributed = sum((Decimal(row["attributed_revenue"]) for row in raw_ads), Decimal("0"))
        expected_roas = (raw_attributed / raw_spend).quantize(Decimal("0.0001"))
        assert group_ads.roas == expected_roas
        location_roas = []
        for location in session.scalars(select(Location)):
            loc_ads = ads_for_date(session, YESTERDAY, location.id)
            if loc_ads.roas is not None:
                location_roas.append(loc_ads.roas)
        if len(location_roas) > 1:
            simple_roas_average = sum(location_roas) / Decimal(len(location_roas))
            assert group_ads.roas != simple_roas_average

        # Expected covers is the summed party size of non-cancelled reservations for today.
        raw_today = [
            row
            for row in backfilled.dataset["opentable"]["reservations"]
            if row["business_date"] == DEMO_DATE.isoformat() and row["status"] != "cancelled"
        ]
        expected_total = sum(row["party_size"] for row in raw_today)
        expected_lunch = sum(row["party_size"] for row in raw_today if row["service"] == "lunch")
        expected_dinner = sum(row["party_size"] for row in raw_today if row["service"] == "dinner")
        assert group_overview.expected_covers_today.total == expected_total
        assert group_overview.expected_covers_today.by_service == {
            "lunch": expected_lunch,
            "dinner": expected_dinner,
        }
        assert group_overview.expected_covers_today.business_date == DEMO_DATE

        # Orders run through yesterday only; reservations include today and the future.
        assert (
            session.scalar(select(func.count(Order.id)).where(Order.business_date >= DEMO_DATE))
            == 0
        )
        max_reservation_date = session.scalar(select(func.max(Reservation.business_date)))
        assert max_reservation_date == DEMO_DATE + timedelta(days=14)

        # Trend is 14 days ending yesterday.
        assert len(group_overview.revenue_trend) == 14
        assert group_overview.revenue_trend[-1].business_date == YESTERDAY
        assert group_overview.revenue_trend[-1].net_revenue == expected_net
        assert group_overview.metrics.prior_week_net_revenue is not None
        assert group_overview.latest_successful_sync is not None
        assert group_overview.demo_date == DEMO_DATE
        assert group_overview.report_status == "complete"
        assert group_overview.has_data is True

        # Today has no orders yet: growth must be N/A, not -100%.
        today_overview = build_overview(session, DEMO_DATE, settings=backfilled.settings)
        assert today_overview.metrics.net_revenue is None
        assert today_overview.metrics.revenue_growth_pct is None
        assert today_overview.metrics.avg_spend_per_guest is None

        # The failed date is stale and warns; yesterday is fresh.
        stale = build_overview(session, FAULT_DATE, settings=backfilled.settings)
        assert stale.freshness.is_stale is True
        assert stale.freshness.missing_sources == ["google_ads"]
        assert stale.report_status == "incomplete"
        assert stale.warnings and "google_ads" in stale.warnings[0]

        fresh = build_overview(session, YESTERDAY, settings=backfilled.settings)
        assert fresh.freshness.is_stale is False
        assert fresh.freshness.missing_sources == []
        assert fresh.warnings == []
    finally:
        session.close()


@pytest.mark.parametrize(
    ("rule_key", "scope_key", "business_date"),
    [
        ("revenue_decline", "chelsea", YESTERDAY),
        ("high_no_show_rate", "soho", YESTERDAY),
        ("reservation_pressure", "mayfair", DEMO_DATE),
        ("marketing_inefficiency", "chelsea", YESTERDAY),
        ("integration_failure", "google_ads", FAULT_DATE),
    ],
)
def test_demo_dataset_triggers_each_alert_rule(
    backfilled, rule_key: str, scope_key: str, business_date: date
) -> None:
    with Session(backfilled.engine) as session:
        alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == rule_key,
                Alert.scope_key == scope_key,
                Alert.business_date == business_date,
            )
        )
        assert alert is not None


def test_refunds_use_original_business_date_and_rerun_is_idempotent(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    day = date(2026, 3, 28)
    first = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert first.provider_statuses == {
        "toast": "success",
        "opentable": "success",
        "google_ads": "success",
    }
    assert first.report_status == "complete"

    with Session(db_engine) as session:
        order = session.scalar(select(Order))
        assert order is not None and order.id is not None
        refund = session.scalar(select(Refund))
        assert refund is not None
        assert refund.business_date == date(2026, 3, 28)
        assert ensure_utc(refund.refunded_at) == datetime(2026, 3, 29, 10, 0, tzinfo=UTC)
        overview_28 = build_overview(
            session, date(2026, 3, 28), location_slug="soho", settings=test_settings
        )
        assert overview_28.metrics.gross_sales == Decimal("100.00")
        assert overview_28.metrics.discounts == Decimal("10.00")
        assert overview_28.metrics.refunds == Decimal("25.00")
        assert overview_28.metrics.net_revenue == Decimal("65.00")
        assert overview_28.metrics.avg_spend_per_guest == Decimal("16.25")
        overview_29 = build_overview(
            session, date(2026, 3, 29), location_slug="soho", settings=test_settings
        )
        assert overview_29.metrics.net_revenue is None
        assert overview_29.metrics.refunds is None

        counts_before = {
            "orders": session.scalar(select(func.count(Order.id))),
            "refunds": session.scalar(select(func.count(Refund.id))),
            "reservations": session.scalar(select(func.count(Reservation.id))),
            "ads": session.scalar(select(func.count(AdPerformance.id))),
            "reports": session.scalar(select(func.count(DailyReport.id))),
            "alerts": session.scalar(select(func.count(Alert.id))),
            "sync_runs": session.scalar(select(func.count(SyncRun.id))),
        }
        assert counts_before["orders"] == 1
        assert counts_before["refunds"] == 1
        assert counts_before["reservations"] == 1
        assert counts_before["ads"] == 1
        assert counts_before["sync_runs"] == 3
        assert counts_before["alerts"] == 0

    second = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert second.provider_statuses == first.provider_statuses
    with Session(db_engine) as session:
        counts_after = {
            "orders": session.scalar(select(func.count(Order.id))),
            "refunds": session.scalar(select(func.count(Refund.id))),
            "reservations": session.scalar(select(func.count(Reservation.id))),
            "ads": session.scalar(select(func.count(AdPerformance.id))),
            "reports": session.scalar(select(func.count(DailyReport.id))),
            "alerts": session.scalar(select(func.count(Alert.id))),
            "sync_runs": session.scalar(select(func.count(SyncRun.id))),
        }
        for key in ("orders", "refunds", "reservations", "ads", "reports", "alerts"):
            assert counts_after[key] == counts_before[key], key
        assert counts_after["sync_runs"] == counts_before["sync_runs"] + 3
        order = session.scalar(select(Order))
        assert order is not None
        assert order.gross_sales == Decimal("100.00")
        assert order.food_sales == Decimal("70.00")
        assert order.beverage_sales == Decimal("30.00")
        refund = session.scalar(select(Refund))
        assert refund is not None
        assert refund.business_date == date(2026, 3, 28)


def test_rerun_keeps_alert_acknowledgement_and_does_not_duplicate_alerts(
    mock_client: TestClient,
) -> None:
    engine = make_test_engine()
    settings = make_test_settings(connector_page_size=25)
    try:
        dataset = generate_dataset(DEMO_DATE, days=10)
        assert mock_client.post("/control/dataset", json=dataset).status_code == 200
        day = date(2026, 3, 28)
        run_pipeline_for(engine, mock_client, settings, day)
        with Session(engine, expire_on_commit=False) as session:
            soho_alert = session.scalar(
                select(Alert).where(
                    Alert.rule_key == "high_no_show_rate",
                    Alert.scope_key == "soho",
                    Alert.business_date == day,
                )
            )
            assert soho_alert is not None
            alert_id = soho_alert.id
            acknowledged_at = datetime(2026, 3, 29, 7, 30, tzinfo=UTC)
            soho_alert.acknowledged_at = acknowledged_at
            session.commit()
            alerts_before = session.scalar(select(func.count(Alert.id)))
            reports_before = session.scalar(select(func.count(DailyReport.id)))

        run_pipeline_for(engine, mock_client, settings, day)

        with Session(engine) as session:
            refreshed = session.scalar(
                select(Alert).where(
                    Alert.rule_key == "high_no_show_rate",
                    Alert.scope_key == "soho",
                    Alert.business_date == day,
                )
            )
            assert refreshed is not None
            assert refreshed.id == alert_id
            assert ensure_utc(refreshed.acknowledged_at) == acknowledged_at
            assert session.scalar(select(func.count(Alert.id))) == alerts_before
            assert session.scalar(select(func.count(DailyReport.id))) == reports_before
    finally:
        dispose_test_engine(engine)


def test_partial_failure_marks_report_incomplete_and_rerun_heals(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    day = date(2026, 3, 28)
    fault = mock_client.post("/control/faults", json={"provider": "google_ads", "status_code": 500})
    assert fault.status_code == 200

    failed = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert failed.provider_statuses == {
        "toast": "success",
        "opentable": "success",
        "google_ads": "failed",
    }
    assert failed.report_status == "incomplete"
    assert failed.missing_sources == ["google_ads"]
    assert mock_client.delete("/control/faults").status_code == 200

    with Session(db_engine) as session:
        report = session.scalar(select(DailyReport).where(DailyReport.business_date == day))
        assert report is not None
        assert report.status == "incomplete"
        assert report.missing_sources == ["google_ads"]
        assert report.successful_sources == ["opentable", "toast"]
        failed_runs = list(
            session.scalars(
                select(SyncRun).where(SyncRun.provider == "google_ads", SyncRun.status == "failed")
            )
        )
        assert len(failed_runs) == 1
        assert failed_runs[0].attempts == 3
        integration_alert = session.scalar(
            select(Alert).where(
                Alert.rule_key == "integration_failure",
                Alert.scope_key == "google_ads",
                Alert.business_date == day,
            )
        )
        assert integration_alert is not None
        assert session.scalar(select(func.count(Order.id))) == 1
        assert session.scalar(select(func.count(Reservation.id))) == 1
        assert session.scalar(select(func.count(AdPerformance.id))) == 0
        overview = build_overview(session, day, settings=test_settings)
        assert overview.freshness.is_stale is True
        assert overview.freshness.missing_sources == ["google_ads"]
        assert overview.warnings
        assert overview.report_status == "incomplete"

    healed = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert healed.provider_statuses == {
        "toast": "success",
        "opentable": "success",
        "google_ads": "success",
    }
    assert healed.report_status == "complete"
    assert healed.missing_sources == []

    with Session(db_engine) as session:
        report = session.scalar(select(DailyReport).where(DailyReport.business_date == day))
        assert report is not None
        assert report.status == "complete"
        assert report.missing_sources == []
        assert report.successful_sources == ["google_ads", "opentable", "toast"]
        assert (
            session.scalar(
                select(func.count(SyncRun.id)).where(
                    SyncRun.provider == "google_ads", SyncRun.status == "failed"
                )
            )
            == 1
        )
        assert (
            session.scalar(
                select(func.count(SyncRun.id)).where(
                    SyncRun.provider == "google_ads", SyncRun.status == "success"
                )
            )
            == 1
        )
        assert session.scalar(select(func.count(AdPerformance.id))) == 1
        overview = build_overview(session, day, settings=test_settings)
        assert overview.freshness.is_stale is False
        assert overview.freshness.missing_sources == []
        assert overview.report_status == "complete"
        assert overview.warnings == []


def test_pipeline_lock_blocks_concurrent_run_and_expired_lock_is_reclaimed(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "holder", 600) is True
    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "second", 600) is False
    with pytest.raises(PipelineBusyError):
        run_pipeline_for(db_engine, mock_client, test_settings, date(2026, 3, 28))
    release_lock(db_engine, PIPELINE_LOCK_NAME, "holder")
    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "expired", -1) is True
    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "fresh", 600) is True
    release_lock(db_engine, PIPELINE_LOCK_NAME, "fresh")

    result = run_pipeline_for(db_engine, mock_client, test_settings, date(2026, 3, 28))
    assert result.provider_statuses == {
        "toast": "success",
        "opentable": "success",
        "google_ads": "success",
    }
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_expired_lock_marks_only_matching_abandoned_runs_failed(db_engine) -> None:
    day = date(2026, 3, 28)
    now = datetime.now(UTC)
    with Session(db_engine) as session:
        session.add(
            PipelineLock(
                name=PIPELINE_LOCK_NAME,
                owner="abandoned-run",
                acquired_at=now - timedelta(seconds=120),
                expires_at=now - timedelta(seconds=60),
            )
        )
        session.add_all(
            [
                SyncRun(
                    run_group_id="abandoned-run",
                    provider="toast",
                    business_date=day,
                    trigger="test",
                    status="running",
                    started_at=now - timedelta(seconds=100),
                ),
                SyncRun(
                    run_group_id="abandoned-run",
                    provider="opentable",
                    business_date=day,
                    trigger="test",
                    status="success",
                    started_at=now - timedelta(seconds=100),
                    finished_at=now - timedelta(seconds=90),
                ),
                SyncRun(
                    run_group_id="unrelated-run",
                    provider="toast",
                    business_date=day,
                    trigger="test",
                    status="running",
                    started_at=now,
                ),
            ]
        )
        session.commit()

    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "recovery-run", 600) is True
    try:
        with Session(db_engine) as session:
            lock = session.scalar(
                select(PipelineLock).where(PipelineLock.name == PIPELINE_LOCK_NAME)
            )
            assert lock is not None
            assert lock.owner == "recovery-run"

            abandoned = session.scalar(
                select(SyncRun).where(
                    SyncRun.run_group_id == "abandoned-run", SyncRun.provider == "toast"
                )
            )
            assert abandoned is not None
            assert abandoned.status == "failed"
            assert abandoned.finished_at is not None
            assert abandoned.duration_ms is not None and abandoned.duration_ms > 0
            assert abandoned.error_message == ABANDONED_RUN_ERROR

            completed = session.scalar(
                select(SyncRun).where(
                    SyncRun.run_group_id == "abandoned-run", SyncRun.provider == "opentable"
                )
            )
            assert completed is not None
            assert completed.status == "success"
            assert completed.error_message is None

            unrelated = session.scalar(
                select(SyncRun).where(SyncRun.run_group_id == "unrelated-run")
            )
            assert unrelated is not None
            assert unrelated.status == "running"
            assert unrelated.finished_at is None
            assert unrelated.error_message is None
    finally:
        release_lock(db_engine, PIPELINE_LOCK_NAME, "recovery-run")


class _ProcessDeath(BaseException):
    """Not an Exception, so the pipeline's per-provider error handling cannot catch it."""


def test_process_death_is_recovered_by_the_next_run(
    db_engine, mock_client: TestClient, test_settings, monkeypatch
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    day = date(2026, 3, 28)

    def die(*_args, **_kwargs):
        raise _ProcessDeath

    # A killed process never reaches release_lock, so the lock row stays behind.
    with monkeypatch.context() as patch:
        patch.setattr("app.pipelines.runner.release_lock", lambda *_args: None)
        patch.setattr("app.connectors.opentable.OpenTableConnector.fetch", die)
        with pytest.raises(_ProcessDeath):
            run_pipeline_for(db_engine, mock_client, test_settings, day)

    with Session(db_engine) as session:
        lock = session.scalar(select(PipelineLock))
        assert lock is not None
        dead_group = lock.owner
        dead_run = session.scalar(select(SyncRun).where(SyncRun.provider == "opentable"))
        assert dead_run is not None
        assert dead_run.run_group_id == dead_group
        assert dead_run.status == "running"

    with pytest.raises(PipelineBusyError):
        run_pipeline_for(db_engine, mock_client, test_settings, day)

    with Session(db_engine) as session:
        lock = session.scalar(select(PipelineLock))
        lock.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()

    recovered = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert set(recovered.provider_statuses.values()) == {"success"}
    assert recovered.report_status == "complete"
    with Session(db_engine) as session:
        dead_runs = {
            run.provider: run
            for run in session.scalars(select(SyncRun).where(SyncRun.run_group_id == dead_group))
        }
        assert dead_runs["toast"].status == "success"
        assert dead_runs["opentable"].status == "failed"
        assert dead_runs["opentable"].error_message == ABANDONED_RUN_ERROR
        assert dead_runs["opentable"].finished_at is not None
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_interrupted_run_is_marked_failed_when_its_lock_is_released(
    db_engine, mock_client: TestClient, test_settings, monkeypatch
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200

    def interrupt(*_args, **_kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("app.connectors.toast.ToastConnector.fetch", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_pipeline_for(db_engine, mock_client, test_settings, date(2026, 3, 28))
    with Session(db_engine) as session:
        run = session.scalar(select(SyncRun))
        assert run is not None
        assert run.status == "failed"
        assert run.error_message == INTERRUPTED_RUN_ERROR
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_running_sync_does_not_hide_the_last_finished_outcome(db_engine) -> None:
    day = date(2026, 3, 28)
    with Session(db_engine) as session:
        for status in ("success", "running"):
            session.add(
                SyncRun(
                    run_group_id=status,
                    provider="toast",
                    business_date=day,
                    trigger="test",
                    status=status,
                    started_at=datetime.now(UTC),
                )
            )
            session.flush()
        assert sync_freshness(session, day, ["toast"]) == (["toast"], [])


@pytest.mark.parametrize("providers", [["resy"], []])
def test_pipeline_provider_subset_rejects_unknown_or_empty_selection(
    db_engine, mock_client: TestClient, test_settings, providers: list[str]
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    with pytest.raises(ValueError, match="unknown or empty provider selection"):
        run_pipeline_for(
            db_engine,
            mock_client,
            test_settings,
            date(2026, 3, 28),
            providers=providers,
        )
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(SyncRun.id))) == 0
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_pipeline_provider_subset_runs_only_requested_provider(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    day = date(2026, 3, 28)
    result = run_pipeline_for(
        db_engine,
        mock_client,
        test_settings,
        day,
        providers=["google_ads", "google_ads"],
    )
    assert result.provider_statuses == {"google_ads": "success"}
    assert result.report_status == "incomplete"
    assert result.missing_sources == ["toast", "opentable"]
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert [(run.provider, run.status) for run in runs] == [("google_ads", "success")]
        assert session.scalar(select(func.count(Order.id))) == 0
        assert session.scalar(select(func.count(Reservation.id))) == 0
        assert session.scalar(select(func.count(AdPerformance.id))) == 1
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_find_unresolved_failures_uses_latest_outcome(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    assert mock_client.post("/control/dataset", json=_tiny_dataset()).status_code == 200
    day = date(2026, 3, 28)
    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    failed = run_pipeline_for(db_engine, mock_client, test_settings, day)
    assert failed.provider_statuses["google_ads"] == "failed"
    with Session(db_engine) as session:
        assert find_unresolved_failures(session) == {day: ["google_ads"]}

    assert mock_client.delete("/control/faults").status_code == 200
    healed = run_pipeline_for(
        db_engine, mock_client, test_settings, day, providers=["google_ads"]
    )
    assert healed.provider_statuses == {"google_ads": "success"}
    with Session(db_engine) as session:
        assert find_unresolved_failures(session) == {}

    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    failed_again = run_pipeline_for(
        db_engine, mock_client, test_settings, day, providers=["google_ads"]
    )
    assert failed_again.provider_statuses == {"google_ads": "failed"}
    with Session(db_engine) as session:
        assert find_unresolved_failures(session) == {day: ["google_ads"]}
    assert mock_client.delete("/control/faults").status_code == 200
