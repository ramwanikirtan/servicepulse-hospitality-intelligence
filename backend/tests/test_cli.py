from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from app import cli
from app.models import AdPerformance, DailyReport, Order, PipelineLock, Reservation, SyncRun
from app.pipelines.replay import find_unresolved_failures
from app.services.locks import PIPELINE_LOCK_NAME, acquire_lock, release_lock
from app.services.overview import build_overview
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from support import make_test_settings, run_pipeline_for


def tiny_dataset() -> dict[str, Any]:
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


def session_factory_for(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


def load_tiny(mock_client: TestClient) -> None:
    response = mock_client.post("/control/dataset", json=tiny_dataset())
    assert response.status_code == 200


def test_cli_run_processes_yesterday_with_demo_date(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(connector_page_size=25)
    code = cli.main(
        ["run"],
        settings=settings,
        session_factory=session_factory_for(db_engine),
        client=mock_client,
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "2026-03-28:" in out
    assert "toast=success, opentable=success, google_ads=success" in out
    assert "report=complete" in out
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert len(runs) == 6
        assert {run.trigger for run in runs} == {"manual"}
        assert {run.business_date for run in runs} == {date(2026, 3, 28)}
        assert session.scalar(select(func.count(Order.id))) == 1
        assert session.scalar(select(func.count(Reservation.id))) == 1
        assert session.scalar(select(func.count(AdPerformance.id))) == 1
        assert session.scalar(select(func.count(PipelineLock.name))) == 0


def test_cli_run_uses_real_london_date_when_demo_date_unset(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(demo_date=None, connector_page_size=25)
    code = cli.main(
        ["run"],
        settings=settings,
        session_factory=session_factory_for(db_engine),
        client=mock_client,
        now=datetime(2026, 3, 29, 12, 0, tzinfo=UTC),
    )
    assert code == 0
    assert "2026-03-28:" in capsys.readouterr().out
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert {run.business_date for run in runs} == {date(2026, 3, 28)}
        assert {run.trigger for run in runs} == {"manual"}


def test_cli_run_failure_then_replay_heals_report_without_duplicates(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(connector_page_size=25)
    factory = session_factory_for(db_engine)
    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )

    code = cli.main(["run"], settings=settings, session_factory=factory, client=mock_client)
    assert code == 1
    first_out = capsys.readouterr().out
    assert "toast=success, opentable=success, google_ads=failed" in first_out
    assert "report=incomplete" in first_out

    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun).order_by(SyncRun.id)))
        assert [(run.provider, run.status) for run in runs] == [
            ("toast", "success"),
            ("opentable", "success"),
            ("google_ads", "failed"),
            ("resy", "success"),
            ("meta_ads", "success"),
            ("quickbooks", "success"),
        ]
        assert runs[2].attempts == 3
        assert runs[2].trigger == "manual"
        assert find_unresolved_failures(session) == {date(2026, 3, 28): ["google_ads"]}
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == date(2026, 3, 28))
        )
        assert report is not None
        assert report.status == "incomplete"
        assert session.scalar(select(func.count(AdPerformance.id))) == 0

    assert mock_client.delete("/control/faults").status_code == 200
    code = cli.main(["replay"], settings=settings, session_factory=factory, client=mock_client)
    assert code == 0
    replay_out = capsys.readouterr().out
    assert "2026-03-28: google_ads=success" in replay_out
    assert "report=complete" in replay_out
    assert "Replay complete: 1 failed date(s) replayed." in replay_out

    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun).order_by(SyncRun.id)))
        assert len(runs) == 7
        replay_run = runs[-1]
        assert (replay_run.provider, replay_run.trigger, replay_run.status) == (
            "google_ads",
            "replay",
            "success",
        )
        assert session.scalar(select(func.count(Order.id))) == 1
        assert session.scalar(select(func.count(Reservation.id))) == 1
        assert session.scalar(select(func.count(AdPerformance.id))) == 1
        order = session.scalar(select(Order))
        assert order is not None
        assert order.gross_sales == Decimal("100.00")
        assert order.food_sales == Decimal("70.00")
        assert order.beverage_sales == Decimal("30.00")
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == date(2026, 3, 28))
        )
        assert report is not None
        assert report.status == "complete"
        assert report.missing_sources == []
        assert find_unresolved_failures(session) == {}

    code = cli.main(["replay"], settings=settings, session_factory=factory, client=mock_client)
    assert code == 0
    assert "No unresolved failed runs to replay." in capsys.readouterr().out
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(SyncRun.id))) == 7


def test_failed_rerun_after_success_marks_report_incomplete_until_replayed(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(connector_page_size=25)
    factory = session_factory_for(db_engine)
    day = date(2026, 3, 28)
    assert cli.main(["run"], settings=settings, session_factory=factory, client=mock_client) == 0
    capsys.readouterr()

    with Session(db_engine) as session:
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == day)
        )
        assert report is not None
        assert report.status == "complete"
        overview = build_overview(session, day, settings=settings)
        assert overview.freshness.is_stale is False

    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    assert cli.main(["run"], settings=settings, session_factory=factory, client=mock_client) == 1
    out = capsys.readouterr().out
    assert "google_ads=failed" in out
    assert "report=incomplete" in out

    with Session(db_engine) as session:
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == day)
        )
        assert report is not None
        assert report.status == "incomplete"
        assert report.missing_sources == ["google_ads"]
        assert report.successful_sources == ["meta_ads", "opentable", "quickbooks", "resy", "toast"]
        overview = build_overview(session, day, settings=settings)
        assert overview.freshness.is_stale is True
        assert overview.freshness.missing_sources == ["google_ads"]
        assert overview.report_status == "incomplete"
        assert session.scalar(select(func.count(Order.id))) == 1
        assert session.scalar(select(func.count(AdPerformance.id))) == 1
        assert session.scalar(select(func.count(SyncRun.id))) == 12

    assert mock_client.delete("/control/faults").status_code == 200
    assert cli.main(["replay"], settings=settings, session_factory=factory, client=mock_client) == 0
    out = capsys.readouterr().out
    assert "google_ads=success | report=complete" in out
    with Session(db_engine) as session:
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == day)
        )
        assert report is not None
        assert report.status == "complete"
        overview = build_overview(session, day, settings=settings)
        assert overview.freshness.is_stale is False
        assert session.scalar(select(func.count(SyncRun.id))) == 13


def test_cli_replay_returns_one_when_provider_still_fails(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(connector_page_size=25)
    factory = session_factory_for(db_engine)
    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    assert cli.main(["run"], settings=settings, session_factory=factory, client=mock_client) == 1
    capsys.readouterr()

    code = cli.main(["replay"], settings=settings, session_factory=factory, client=mock_client)
    assert code == 1
    out = capsys.readouterr().out
    assert "google_ads=failed" in out
    assert "report=incomplete" in out

    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun).order_by(SyncRun.id)))
        assert len(runs) == 7
        assert (runs[-1].provider, runs[-1].trigger, runs[-1].status) == (
            "google_ads",
            "replay",
            "failed",
        )
        assert find_unresolved_failures(session) == {date(2026, 3, 28): ["google_ads"]}
        report = session.scalar(
            select(DailyReport).where(DailyReport.business_date == date(2026, 3, 28))
        )
        assert report is not None
        assert report.status == "incomplete"
    assert mock_client.delete("/control/faults").status_code == 200


def test_cli_backfill_runs_inclusive_range_and_rejects_invalid_range(
    db_engine, mock_client: TestClient, capsys
) -> None:
    load_tiny(mock_client)
    settings = make_test_settings(connector_page_size=25)
    factory = session_factory_for(db_engine)
    code = cli.main(
        ["backfill", "--from", "2026-03-27", "--to", "2026-03-28"],
        settings=settings,
        session_factory=factory,
        client=mock_client,
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "2026-03-27:" in out
    assert "2026-03-28:" in out
    assert "Backfill complete: 2 date(s) from 2026-03-27 to 2026-03-28." in out
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert len(runs) == 12
        assert {run.business_date for run in runs} == {date(2026, 3, 27), date(2026, 3, 28)}
        assert {run.trigger for run in runs} == {"backfill"}
        assert session.scalar(select(func.count(Order.id))) == 1
        reports = list(session.scalars(select(DailyReport).order_by(DailyReport.business_date)))
        assert [report.business_date for report in reports] == [
            date(2026, 3, 27),
            date(2026, 3, 28),
        ]
        assert {report.status for report in reports} == {"complete"}

    code = cli.main(
        ["backfill", "--from", "2026-03-28", "--to", "2026-03-27"],
        settings=settings,
        session_factory=factory,
        client=mock_client,
    )
    assert code == 2
    assert "--from must be on or before --to" in capsys.readouterr().err
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(SyncRun.id))) == 12


def test_cli_commands_report_busy_lock(
    db_engine, mock_client: TestClient, capsys
) -> None:
    settings = make_test_settings(connector_page_size=25)
    factory = session_factory_for(db_engine)
    load_tiny(mock_client)
    assert (
        mock_client.post(
            "/control/faults", json={"provider": "google_ads", "status_code": 500}
        ).status_code
        == 200
    )
    failed = run_pipeline_for(db_engine, mock_client, settings, date(2026, 3, 28))
    assert failed.provider_statuses["google_ads"] == "failed"
    assert mock_client.delete("/control/faults").status_code == 200
    assert acquire_lock(db_engine, PIPELINE_LOCK_NAME, "holder", 600) is True
    commands = [
        ["run"],
        ["backfill", "--from", "2026-03-28", "--to", "2026-03-28"],
        ["replay"],
    ]
    try:
        for argv in commands:
            code = cli.main(argv, settings=settings, session_factory=factory, client=mock_client)
            assert code == 2
            err = capsys.readouterr().err
            assert "Pipeline busy: another pipeline run is already in progress" in err
    finally:
        release_lock(db_engine, PIPELINE_LOCK_NAME, "holder")
    with Session(db_engine) as session:
        assert session.scalar(select(func.count(SyncRun.id))) == 6
        assert session.scalar(select(func.count(PipelineLock.name))) == 0
        assert find_unresolved_failures(session) == {date(2026, 3, 28): ["google_ads"]}


def test_cli_scheduler_dispatches_to_scheduler(monkeypatch) -> None:
    settings = make_test_settings()
    captured: list[object] = []

    def fake_scheduler(passed_settings) -> int:
        captured.append(passed_settings)
        return 0

    monkeypatch.setattr("app.cli.run_scheduler_cli", fake_scheduler)
    assert cli.main(["scheduler"], settings=settings) == 0
    assert captured == [settings]
