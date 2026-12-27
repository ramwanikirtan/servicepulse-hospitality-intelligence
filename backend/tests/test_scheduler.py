from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from app.core.config import Settings
from app.core.time import business_today, default_business_date
from app.models import SchedulerHeartbeat, SyncRun
from app.pipelines.runner import PipelineBusyError, PipelineResult
from app.scheduler import (
    next_run_at,
    run_scheduled_pipeline,
    run_scheduler,
    run_scheduler_cli,
)
from app.seeding.generator import generate_dataset
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from support import make_test_settings, provider_statuses


def no_demo_settings(**overrides) -> Settings:
    values = {"_env_file": None, "demo_date": None, "timezone": "Europe/London"}
    values.update(overrides)
    return Settings(**values)


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


def test_business_today_uses_demo_date_when_set_and_london_date_otherwise() -> None:
    demo_settings = no_demo_settings(demo_date=date(2026, 3, 29))
    moment = datetime(2026, 6, 1, 23, 30, tzinfo=UTC)
    assert business_today(demo_settings, now=moment) == date(2026, 3, 29)
    assert default_business_date(demo_settings, now=moment) == date(2026, 3, 28)

    real_settings = no_demo_settings()
    # 23:30 UTC on 29 March is already 00:30 BST on 30 March in London.
    assert business_today(real_settings, now=moment.replace(month=3, day=29)) == date(2026, 3, 30)
    assert default_business_date(
        real_settings, now=moment.replace(month=3, day=29)
    ) == date(2026, 3, 29)


def test_next_run_at_is_0500_london_across_dst() -> None:
    assert next_run_at(datetime(2026, 3, 28, 4, 59, tzinfo=UTC), "Europe/London") == datetime(
        2026, 3, 28, 5, 0, tzinfo=UTC
    )
    # At exactly 05:00 the next run is the following day; 29 March is BST (UTC+1).
    assert next_run_at(datetime(2026, 3, 28, 5, 0, tzinfo=UTC), "Europe/London") == datetime(
        2026, 3, 29, 4, 0, tzinfo=UTC
    )
    assert next_run_at(datetime(2026, 6, 1, 12, 0, tzinfo=UTC), "Europe/London") == datetime(
        2026, 6, 2, 4, 0, tzinfo=UTC
    )
    # Clocks go back on 25 October 2026; 05:00 local is 05:00 UTC again.
    assert next_run_at(datetime(2026, 10, 24, 20, 0, tzinfo=UTC), "Europe/London") == datetime(
        2026, 10, 25, 5, 0, tzinfo=UTC
    )


def test_run_scheduled_pipeline_processes_day_before_demo_date(
    db_engine, mock_client: TestClient
) -> None:
    dataset = generate_dataset(date(2026, 3, 29), days=2)
    assert mock_client.post("/control/dataset", json=dataset).status_code == 200
    settings = make_test_settings(connector_page_size=25)
    result = run_scheduled_pipeline(
        settings,
        session_factory=make_session_factory(db_engine),
        client=mock_client,
    )
    assert result.business_date == date(2026, 3, 28)
    assert result.provider_statuses == provider_statuses()
    assert result.report_status == "complete"
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert len(runs) == 6
        assert {run.trigger for run in runs} == {"schedule"}
        assert {run.business_date for run in runs} == {date(2026, 3, 28)}


def test_run_scheduled_pipeline_uses_real_london_day_when_demo_date_unset(
    db_engine, mock_client: TestClient
) -> None:
    dataset = generate_dataset(date(2026, 3, 30), days=2)
    assert mock_client.post("/control/dataset", json=dataset).status_code == 200
    settings = make_test_settings(demo_date=None, connector_page_size=25)
    # 23:30 UTC on 29 March is 00:30 BST on 30 March, so the target is 29 March.
    result = run_scheduled_pipeline(
        settings,
        now=datetime(2026, 3, 29, 23, 30, tzinfo=UTC),
        session_factory=make_session_factory(db_engine),
        client=mock_client,
    )
    assert result.business_date == date(2026, 3, 29)
    assert result.report_status == "complete"
    with Session(db_engine) as session:
        runs = list(session.scalars(select(SyncRun)))
        assert len(runs) == 6
        assert {run.trigger for run in runs} == {"schedule"}
        assert {run.business_date for run in runs} == {date(2026, 3, 29)}


class StopAfterOneWait:
    def __init__(self) -> None:
        self.waited: list[float] = []
        self.stopped = False

    def is_set(self) -> bool:
        return self.stopped

    def wait(self, timeout: float) -> bool:
        self.waited.append(timeout)
        self.stopped = True
        return False


def dummy_result() -> PipelineResult:
    return PipelineResult(
        business_date=date(2026, 3, 28),
        run_group_id="group",
        provider_statuses={"toast": "success"},
        missing_sources=[],
        report_status="complete",
        alerts_evaluated=0,
        duration_ms=1,
    )


def test_scheduler_loop_sleeps_until_next_run_and_calls_runner() -> None:
    settings = make_test_settings()
    stop = StopAfterOneWait()
    calls: list[Settings] = []

    def runner(passed_settings: Settings) -> PipelineResult:
        calls.append(passed_settings)
        return dummy_result()

    run_scheduler(
        settings,
        stop_event=stop,
        current_time=lambda: datetime(2026, 3, 28, 4, 0, tzinfo=UTC),
        runner=runner,
    )
    assert stop.waited == [3600.0]
    assert calls == [settings]


@pytest.mark.parametrize(
    ("error", "log_text"),
    [
        (PipelineBusyError("busy"), "scheduler_skipped_busy"),
        (RuntimeError("boom"), "scheduler_run_failed"),
    ],
)
def test_scheduler_loop_logs_failures_and_keeps_running(
    error: Exception, log_text: str, caplog: pytest.LogCaptureFixture
) -> None:
    settings = make_test_settings()
    stop = StopAfterOneWait()

    def runner(_settings: Settings) -> PipelineResult:
        raise error

    with caplog.at_level("INFO"):
        run_scheduler(
            settings,
            stop_event=stop,
            current_time=lambda: datetime(2026, 3, 28, 4, 0, tzinfo=UTC),
            runner=runner,
        )
    assert log_text in caplog.text


def test_run_scheduler_cli_returns_after_scheduler_stops(db_engine, monkeypatch) -> None:
    captured = {}

    def fake_run_scheduler(settings: Settings, *, stop_event=None, **kwargs) -> None:
        captured["settings"] = settings
        assert stop_event is not None
        stop_event.set()

    monkeypatch.setattr("app.scheduler.run_scheduler", fake_run_scheduler)
    factory = make_session_factory(db_engine)
    monkeypatch.setattr("app.scheduler.get_session_factory", lambda: factory)
    settings = make_test_settings()
    assert run_scheduler_cli(settings) == 0
    assert captured["settings"] == settings
    with Session(db_engine) as session:
        assert session.get(SchedulerHeartbeat, "nightly") is not None
