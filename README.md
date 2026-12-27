# ServicePulse

ServicePulse is a hospitality operations dashboard for a small group of London
restaurants. A Python data pipeline pulls data from provider APIs, validates and
stores it in PostgreSQL, and a React dashboard shows daily performance, alerts
and a morning briefing.

**Status: work in progress.** The pipeline, scheduling, API, dashboard and all six
provider integrations are in place; fuller documentation is still being added.

**All providers are simulated.** A local mock HTTP service stands in for every
provider. No real provider credentials are used and no live restaurant data is
shown.

Tech stack: Python 3.12+, FastAPI, SQLAlchemy, Alembic, PostgreSQL, React,
TypeScript, Vite, Tailwind CSS, Docker Compose and GitHub Actions.

## Dashboard

![Overview page](docs/images/overview.png)

| Page | What it shows |
| --- | --- |
| Overview | Net revenue, covers, average spend, no-show rate, trend, locations |
| Morning briefing | Template-based summary, actions and freshness; every statement names its metric |
| Revenue | Daily and hourly trends, food vs beverage, discounts, refunds, locations |
| Reservations | Expected covers, statuses, time slots, no-shows, booking sources |
| Marketing | Spend, clicks, impressions, attributed revenue, ROAS, campaigns |
| Alerts | Severity, observed value, threshold and acknowledgement |
| Integrations | Last sync, run history, record counts, retries, failures, manual sync |

![Morning briefing](docs/images/briefing.png)
![Revenue page](docs/images/revenue.png)
![Integrations page after a simulated Google Ads failure](docs/images/integrations-failure.png)

The screenshots are of the running app with the seeded demo data.

## Connectors

| Provider | Data | Needed for a complete daily report |
| --- | --- | --- |
| Toast | Orders and refunds | Yes |
| OpenTable | Reservations | Yes |
| Resy | Reservations | Yes |
| Google Ads | Campaign performance | Yes |
| Meta Ads | Campaign performance | Yes |
| QuickBooks | Expenses | No, stored for information only |

Every connector follows pages, applies a timeout, retries network errors, 429 and
5xx responses up to three times, and rejects invalid records.

## Running the pipeline

The backend image contains a CLI (`python -m app.cli`):

- `run` — run the pipeline once for the day before "today" (`DEMO_DATE` if
  set, otherwise the real date in `TIMEZONE`).
- `backfill --from YYYY-MM-DD --to YYYY-MM-DD` — run every date in the inclusive
  range.
- `reconcile --from YYYY-MM-DD --to YYYY-MM-DD` — read-only check that every date was
  synced and that database counts and totals match each provider.
- `replay` — retry provider/date pairs whose latest recorded run failed.
- `scheduler` — run the nightly 05:00 Europe/London scheduler. Docker Compose
  starts this as the separate `scheduler` service.
- `scheduler-health` — exit 0 if the scheduler reported in the last three minutes.

With Compose running: `docker compose exec backend python -m app.cli run`.
From the `backend` directory locally: `python -m app.cli run`.

## API

Interactive OpenAPI docs are available at `/docs`.

Read endpoints:

- `GET /health`, `GET /api/v1/overview`, `GET /api/v1/locations`
- `GET /api/v1/revenue` — daily summary, food and beverage sales, 24 hourly
  buckets, lunch/dinner `service_split`, location breakdown and a 14-day trend.
  Food/beverage values are `null` for orders synced before those fields existed
  until the date is re-synced.
- `GET /api/v1/reservations` — covers, statuses, services, time slots, sources,
  no-show and cancellation rates
- `GET /api/v1/marketing` — spend, attributed revenue, ROAS, CPC, clicks,
  impressions, campaigns and a 14-day trend
- `GET /api/v1/reports/daily` — group-level deterministic report for a date
- `GET /api/v1/jobs/status` — scheduler health, last run and last successful run
- `GET /api/v1/alerts`, `GET /api/v1/integrations`, `GET /api/v1/sync-runs`

Write endpoints:

- `POST /api/v1/reports/generate` — refresh a daily report
- `POST /api/v1/alerts/{id}/acknowledge` — acknowledge an alert
- `POST /api/v1/sync-runs` — start a manual sync and return `202` with a
  `run_group_id`; returns `409` if a pipeline run already holds the lock. The
  run executes through in-process FastAPI background tasks and its per-provider
  results/failures appear in `/api/v1/sync-runs` and `/api/v1/integrations`.
  This is best-effort work: a process restart after `202` can lose the accepted
  run, so retry manually or use the CLI after a restart.

This is a portfolio project; more complete setup, architecture and demo
documentation will be added as the remaining stages are completed.
