from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_session_factory
from app.core.logging import configure_logging
from app.core.time import business_today, now_utc
from app.pipelines.replay import replay_unresolved_failures
from app.pipelines.runner import PipelineBusyError, PipelineResult, run_pipeline
from app.scheduler import next_run_at, run_scheduler_cli
from app.services.monitoring import scheduler_health
from app.services.reconciliation import reconcile

RUN_COMMAND = "run"
BACKFILL_COMMAND = "backfill"
REPLAY_COMMAND = "replay"
RECONCILE_COMMAND = "reconcile"
SCHEDULER_COMMAND = "scheduler"
SCHEDULER_HEALTH_COMMAND = "scheduler-health"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="ServicePulse pipeline commands.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        RUN_COMMAND,
        help="Run the pipeline once for the day before today.",
    )

    backfill = subparsers.add_parser(
        BACKFILL_COMMAND,
        help="Run the pipeline for every date in an inclusive range.",
    )
    reconcile_parser = subparsers.add_parser(
        RECONCILE_COMMAND,
        help="Compare source and database totals without changing anything.",
    )
    for ranged in (backfill, reconcile_parser):
        ranged.add_argument(
            "--from",
            dest="date_from",
            required=True,
            type=date.fromisoformat,
            help="First business date (YYYY-MM-DD).",
        )
        ranged.add_argument(
            "--to",
            dest="date_to",
            required=True,
            type=date.fromisoformat,
            help="Last business date (YYYY-MM-DD), inclusive.",
        )

    subparsers.add_parser(
        REPLAY_COMMAND,
        help="Replay unresolved failed provider runs.",
    )
    subparsers.add_parser(
        SCHEDULER_COMMAND,
        help="Run the nightly 05:00 scheduler in the configured timezone.",
    )
    subparsers.add_parser(
        SCHEDULER_HEALTH_COMMAND,
        help="Exit with 0 if the scheduler reported a recent heartbeat, otherwise 1.",
    )
    return parser


def format_result(result: PipelineResult) -> str:
    statuses = ", ".join(
        f"{provider}={status}" for provider, status in result.provider_statuses.items()
    )
    return (
        f"{result.business_date.isoformat()}: {statuses} | report={result.report_status} "
        f"| alerts={result.alerts_evaluated} | duration_ms={result.duration_ms}"
    )


def has_failed_provider(result: PipelineResult) -> bool:
    return any(status == "failed" for status in result.provider_statuses.values())


def run_once(
    settings: Settings,
    *,
    session_factory: sessionmaker[Session],
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> PipelineResult:
    demo_date = business_today(settings, now=now)
    business_date = demo_date - timedelta(days=1)
    with session_factory() as session:
        return run_pipeline(
            session,
            business_date,
            trigger="manual",
            settings=settings,
            client=client,
            demo_date=demo_date,
        )


def backfill(
    settings: Settings,
    date_from: date,
    date_to: date,
    *,
    session_factory: sessionmaker[Session],
    client: httpx.Client | None = None,
    demo_date: date | None = None,
) -> list[PipelineResult]:
    if date_from > date_to:
        raise ValueError("--from must be on or before --to")
    effective_demo_date = demo_date or business_today(settings)
    results: list[PipelineResult] = []
    with session_factory() as session:
        current = date_from
        while current <= date_to:
            results.append(
                run_pipeline(
                    session,
                    current,
                    trigger="backfill",
                    settings=settings,
                    client=client,
                    demo_date=effective_demo_date,
                )
            )
            current += timedelta(days=1)
    return results


def replay(
    settings: Settings,
    *,
    session_factory: sessionmaker[Session],
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> list[PipelineResult]:
    demo_date = business_today(settings, now=now)
    with session_factory() as session:
        return replay_unresolved_failures(
            session,
            settings=settings,
            client=client,
            demo_date=demo_date,
        )


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    if args.command == SCHEDULER_COMMAND:
        return run_scheduler_cli(settings)

    factory = session_factory or get_session_factory()
    if args.command == SCHEDULER_HEALTH_COMMAND:
        with factory() as session:
            moment = now or now_utc()
            health = scheduler_health(session, next_run_at(moment, settings.timezone), moment)
        print(f"Scheduler: {health.status}", flush=True)
        return 0 if health.status == "healthy" else 1

    owns_client = client is None
    http_client = client or httpx.Client(timeout=settings.http_timeout_seconds)
    try:
        if args.command == RUN_COMMAND:
            try:
                result = run_once(settings, session_factory=factory, client=http_client, now=now)
            except PipelineBusyError as exc:
                print(f"Pipeline busy: {exc}", file=sys.stderr, flush=True)
                return 2
            print(format_result(result), flush=True)
            return 1 if has_failed_provider(result) else 0

        if args.command in (BACKFILL_COMMAND, RECONCILE_COMMAND) and args.date_from > args.date_to:
            print("--from must be on or before --to", file=sys.stderr, flush=True)
            return 2

        if args.command == RECONCILE_COMMAND:
            with factory() as session:
                issues = reconcile(session, args.date_from, args.date_to, settings, http_client)
            for issue in issues:
                print(f"{issue.business_date.isoformat()} {issue.provider}: {issue.problem}")
            print(f"Reconciliation complete: {len(issues)} issue(s) found.", flush=True)
            return 1 if issues else 0

        if args.command == BACKFILL_COMMAND:
            try:
                results = backfill(
                    settings,
                    args.date_from,
                    args.date_to,
                    session_factory=factory,
                    client=http_client,
                )
            except PipelineBusyError as exc:
                print(f"Pipeline busy: {exc}", file=sys.stderr, flush=True)
                return 2
            for result in results:
                print(format_result(result), flush=True)
            print(
                f"Backfill complete: {len(results)} date(s) from "
                f"{args.date_from.isoformat()} to {args.date_to.isoformat()}.",
                flush=True,
            )
            return 1 if any(has_failed_provider(result) for result in results) else 0

        if args.command == REPLAY_COMMAND:
            try:
                results = replay(
                    settings,
                    session_factory=factory,
                    client=http_client,
                    now=now,
                )
            except PipelineBusyError as exc:
                print(f"Pipeline busy: {exc}", file=sys.stderr, flush=True)
                return 2
            if not results:
                print("No unresolved failed runs to replay.", flush=True)
                return 0
            for result in results:
                print(format_result(result), flush=True)
            print(f"Replay complete: {len(results)} failed date(s) replayed.", flush=True)
            return 1 if any(has_failed_provider(result) for result in results) else 0
    finally:
        if owns_client:
            http_client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
