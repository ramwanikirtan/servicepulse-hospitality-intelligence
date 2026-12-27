from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from sqlalchemy import func, select

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import get_settings  # noqa: E402
from app.core.db import get_session_factory  # noqa: E402
from app.core.time import business_today  # noqa: E402
from app.models import DailyReport, Order, Reservation, SyncRun  # noqa: E402
from app.pipelines.runner import CONNECTORS, run_pipeline  # noqa: E402
from app.seeding.generator import generate_dataset  # noqa: E402

FAILED_RUN_OFFSET_DAYS = 7
FAILED_PROVIDER = "google_ads"


def wait_for_mock(base_url: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_error = "not started"
    while time.monotonic() < deadline:
        try:
            response = httpx.get(base_url.rstrip("/") + "/health", timeout=2.0)
            if response.status_code == 200:
                return
            last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError(f"Mock providers not ready at {base_url}: {last_error}")


def post_dataset(client: httpx.Client, base_url: str, dataset: dict) -> dict:
    response = client.post(base_url.rstrip("/") + "/control/dataset", json=dataset)
    response.raise_for_status()
    return response.json()


def set_fault(client: httpx.Client, base_url: str, provider: str, status_code: int) -> None:
    response = client.post(
        base_url.rstrip("/") + "/control/faults",
        json={"provider": provider, "status_code": status_code},
    )
    response.raise_for_status()


def clear_faults(client: httpx.Client, base_url: str) -> None:
    response = client.delete(base_url.rstrip("/") + "/control/faults")
    response.raise_for_status()


def database_is_seeded(session_factory, demo_date: date, days: int) -> bool:
    yesterday = demo_date - timedelta(days=1)
    start = demo_date - timedelta(days=days)
    fault_date = demo_date - timedelta(days=FAILED_RUN_OFFSET_DAYS)
    with session_factory() as session:
        has_orders = bool(
            session.scalar(select(func.count(Order.id)).where(Order.business_date == yesterday))
        )
        has_today_reservations = bool(
            session.scalar(
                select(func.count(Reservation.id)).where(Reservation.business_date == demo_date)
            )
        )
        has_yesterday_report = (
            session.scalar(select(DailyReport.id).where(DailyReport.business_date == yesterday))
            is not None
        )
        # A database seeded before a provider was added needs another backfill.
        synced_providers = set(
            session.scalars(select(SyncRun.provider).where(SyncRun.business_date == yesterday))
        )
        has_fault_report = True
        if start <= fault_date <= yesterday:
            has_fault_report = (
                session.scalar(
                    select(DailyReport.id).where(DailyReport.business_date == fault_date)
                )
                is not None
            )
    return (
        has_orders
        and has_today_reservations
        and has_yesterday_report
        and has_fault_report
        and synced_providers >= set(CONNECTORS)
    )


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate mock provider data and backfill ServicePulse through the pipeline."
    )
    parser.add_argument("--base-url", default=None, help="Mock provider base URL")
    parser.add_argument("--demo-date", default=None, help="YYYY-MM-DD demo date")
    parser.add_argument("--days", type=int, default=None, help="History days to backfill")
    parser.add_argument(
        "--skip-dataset",
        action="store_true",
        help="Do not POST the generated dataset to the mock providers",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run the backfill even if the database already looks seeded",
    )
    parser.add_argument(
        "--skip-fault",
        action="store_true",
        help="Do not inject the historical Google Ads failure",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    demo_date = date.fromisoformat(args.demo_date) if args.demo_date else business_today(settings)
    days = args.days if args.days is not None else settings.backfill_days
    base_url = args.base_url or settings.mock_base_url
    settings = settings.model_copy(update={"mock_base_url": base_url, "demo_date": demo_date})

    dataset = generate_dataset(demo_date, days=days)
    wait_for_mock(base_url)
    session_factory = get_session_factory()

    with httpx.Client(timeout=60.0) as client:
        if not args.skip_dataset:
            counts = post_dataset(client, base_url, dataset)["counts"]
            print(
                "Mock providers loaded: "
                f"{counts['orders']} orders, {counts['reservations']} reservations, "
                f"{counts['campaigns']} ad rows, {counts['expenses']} expenses",
                flush=True,
            )

        if not args.force and database_is_seeded(session_factory, demo_date, days):
            print(
                "Database already has a completed backfill; skipping pipeline runs. "
                "Use --force to backfill again (idempotent).",
                flush=True,
            )
            return 0

        start = demo_date - timedelta(days=days)
        yesterday = demo_date - timedelta(days=1)
        fault_date = demo_date - timedelta(days=FAILED_RUN_OFFSET_DAYS)
        backfill_dates = [start + timedelta(days=offset) for offset in range(days)]
        run_dates = [*backfill_dates, demo_date]
        failed_sources = 0

        for day in run_dates:
            inject_fault = (
                day == fault_date and start <= fault_date <= yesterday and not args.skip_fault
            )
            if inject_fault:
                set_fault(client, base_url, FAILED_PROVIDER, 500)
            try:
                with session_factory() as session:
                    result = run_pipeline(
                        session,
                        day,
                        trigger="seed",
                        settings=settings,
                        client=client,
                        demo_date=demo_date,
                    )
            finally:
                if inject_fault:
                    clear_faults(client, base_url)
            failed_sources += sum(
                1 for status in result.provider_statuses.values() if status == "failed"
            )
            statuses = ", ".join(
                f"{provider}={status}" for provider, status in result.provider_statuses.items()
            )
            print(
                f"{day.isoformat()}: {statuses} | report={result.report_status} "
                f"| alerts={result.alerts_evaluated}",
                flush=True,
            )

    print(
        f"Seed complete: {len(run_dates)} pipeline runs for {start.isoformat()}.."
        f"{demo_date.isoformat()}, {failed_sources} failed connector run(s).",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
