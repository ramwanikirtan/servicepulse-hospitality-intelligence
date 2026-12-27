"""Structured logs, job monitoring and safe configuration."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from app import cli
from app.core.config import Settings
from app.core.logging import JsonFormatter, redact
from app.models import SchedulerHeartbeat, SyncRun
from app.services.monitoring import heartbeat, record_heartbeat
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from support import PROVIDERS, make_api_client, make_test_settings, run_pipeline_for

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 3, 28)
NOW = datetime(2026, 3, 29, 12, 0, tzinfo=UTC)


def as_json(record: logging.LogRecord) -> dict:
    return json.loads(JsonFormatter().format(record))


def test_each_provider_sync_logs_run_id_duration_count_and_error(
    db_engine, mock_client: TestClient, test_settings, caplog: pytest.LogCaptureFixture
) -> None:
    mock_client.post("/control/faults", json={"provider": "toast", "status_code": 500})
    with caplog.at_level("INFO", logger="app.pipelines.runner"):
        result = run_pipeline_for(db_engine, mock_client, test_settings, DAY)
    entries = [as_json(record) for record in caplog.records if record.name.startswith("app.")]
    syncs = {e["provider"]: e for e in entries if e["event"] == "provider_sync_finished"}
    assert list(syncs) == PROVIDERS
    for entry in syncs.values():
        assert entry["run_id"] == result.run_group_id
        assert entry["business_date"] == "2026-03-28"
        assert entry["duration_ms"] >= 0
        assert entry["record_count"] == 0
    assert (syncs["toast"]["level"], syncs["toast"]["status"]) == ("ERROR", "failed")
    assert "HTTP 500 after 3 attempts" in syncs["toast"]["error"]
    assert (syncs["resy"]["level"], syncs["resy"]["error"]) == ("INFO", None)
    assert entries[-1]["event"] == "pipeline_finished"
    assert entries[-1]["missing_sources"] == ["toast"]


def test_logs_are_one_json_line_and_hide_url_passwords() -> None:
    try:
        raise RuntimeError("cannot reach postgresql://app:hunter2@db/servicepulse")
    except RuntimeError as error:
        record = logging.getLogger("app").makeRecord(
            "app", logging.ERROR, __file__, 1, "failed\nbadly", (), (type(error), error, None)
        )
    line = JsonFormatter().format(record)
    assert "\n" not in line
    assert "hunter2" not in line
    assert "postgresql://app:***@db" in json.loads(line)["exception"]
    assert redact("http://mock-providers:8100/health") == "http://mock-providers:8100/health"


def test_settings_do_not_print_the_database_password() -> None:
    settings = make_test_settings(database_url="postgresql://app:hunter2@db/servicepulse")
    assert "hunter2" not in repr(settings)


def test_env_example_and_compose_list_every_setting() -> None:
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"^([A-Z_]+)=", example, flags=re.MULTILINE))
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    settings = {name.upper() for name in Settings.model_fields}
    assert settings <= documented
    assert set(re.findall(r"\$\{([A-Z_]+)", compose)) <= documented
    assert settings <= set(re.findall(r"^  ([A-Z_]+):", compose, flags=re.MULTILINE))


def test_heartbeat_keeps_updating_until_the_scheduler_stops(db_engine) -> None:
    factory = sessionmaker(bind=db_engine)
    beats = threading.Semaphore(0)

    def counting_factory() -> Session:
        beats.release()
        return factory()

    with heartbeat(counting_factory, interval_seconds=0.01):
        for _ in range(3):
            assert beats.acquire(timeout=5)
    with Session(db_engine) as session:
        row = session.scalars(select(SchedulerHeartbeat)).one()
        assert row.last_seen_at > row.started_at


def test_heartbeat_survives_a_database_error(db_engine, caplog) -> None:
    factory = sessionmaker(bind=db_engine)
    calls = threading.Semaphore(0)
    attempts = []

    def flaky_factory() -> Session:
        attempts.append(1)
        calls.release()
        if len(attempts) == 1:
            raise RuntimeError("database restarting")
        return factory()

    with heartbeat(flaky_factory, interval_seconds=0.01):
        for _ in range(2):
            assert calls.acquire(timeout=5)
    assert "scheduler_heartbeat_failed" in caplog.text
    with Session(db_engine) as session:
        assert session.scalars(select(SchedulerHeartbeat)).one()


@pytest.mark.parametrize(
    ("last_seen", "status", "exit_code"),
    [
        (None, "never_started", 1),
        (NOW - timedelta(minutes=3), "healthy", 0),
        (NOW - timedelta(minutes=3, seconds=1), "stale", 1),
    ],
)
def test_scheduler_health_command(
    db_engine, capsys, last_seen: datetime | None, status: str, exit_code: int
) -> None:
    if last_seen is not None:
        with Session(db_engine) as session:
            record_heartbeat(session, last_seen, last_seen)
    code = cli.main(
        ["scheduler-health"],
        settings=make_test_settings(),
        session_factory=sessionmaker(bind=db_engine),
        now=NOW,
    )
    assert code == exit_code
    assert f"Scheduler: {status}" in capsys.readouterr().out


def test_job_status_reports_last_run_last_success_and_scheduler(
    db_engine, mock_client: TestClient, test_settings
) -> None:
    with make_api_client(db_engine, settings=test_settings) as api:

        def status() -> dict:
            response = api.get("/api/v1/jobs/status")
            assert response.status_code == 200
            return response.json()

        empty = status()
        assert empty["scheduler"]["status"] == "never_started"
        assert empty["last_run"] is None and empty["last_success"] is None

        good = run_pipeline_for(db_engine, mock_client, test_settings, DAY, trigger="schedule")
        mock_client.post("/control/faults", json={"provider": "toast", "status_code": 500})
        bad = run_pipeline_for(db_engine, mock_client, test_settings, DAY, trigger="manual")
        with Session(db_engine) as session:
            record_heartbeat(session, datetime.now(UTC), datetime.now(UTC))

        body = status()
        assert body["scheduler"]["status"] == "healthy"
        next_run = datetime.fromisoformat(body["scheduler"]["next_run_at"])
        assert timedelta(0) < next_run - datetime.now(UTC) <= timedelta(hours=25)
        assert body["last_run"]["run_group_id"] == bad.run_group_id
        assert (body["last_run"]["status"], body["last_run"]["failed_providers"]) == ("failed", 1)
        assert body["last_success"]["run_group_id"] == good.run_group_id
        assert body["last_scheduled_run"]["run_group_id"] == good.run_group_id

        with Session(db_engine) as session:
            session.add(
                SyncRun(
                    run_group_id="in-progress",
                    provider="toast",
                    business_date=DAY,
                    trigger="manual",
                    status="running",
                    started_at=datetime.now(UTC),
                )
            )
            session.commit()
        running = status()["last_run"]
        assert (running["status"], running["finished_at"]) == ("running", None)
