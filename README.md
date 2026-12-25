# ServicePulse

ServicePulse is a hospitality operations dashboard for a small group of London
restaurants. A Python data pipeline pulls data from provider APIs, validates and
stores it in PostgreSQL, and a React dashboard shows daily performance, alerts
and (in later stages) a morning briefing.

**Status: work in progress.** The foundation, data pipeline, Overview page and
CI are in place; the remaining dashboard pages, scheduling, extra providers and
documentation are still being built.

**All providers are simulated.** Toast, OpenTable, Resy, QuickBooks, Google Ads
and Meta Ads are represented by local mock HTTP services. No real provider
credentials are used and no live restaurant data is shown.

Tech stack: Python 3.12+, FastAPI, SQLAlchemy, Alembic, PostgreSQL, React,
TypeScript, Vite, Tailwind CSS, Docker Compose and GitHub Actions.

## Running the pipeline

The backend image contains a CLI (`python -m app.cli`):

- `run` — run the pipeline once for the day before "today" (`DEMO_DATE` if
  set, otherwise the real date in `TIMEZONE`).
- `backfill --from YYYY-MM-DD --to YYYY-MM-DD` — run every date in the inclusive
  range.
- `replay` — retry provider/date pairs whose latest recorded run failed.
- `scheduler` — run the nightly 05:00 Europe/London scheduler. Docker Compose
  starts this as the separate `scheduler` service.

With Compose running: `docker compose exec backend python -m app.cli run`.
From the `backend` directory locally: `python -m app.cli run`.

This is a portfolio project; more complete setup, architecture and demo
documentation will be added as the remaining stages are completed.
