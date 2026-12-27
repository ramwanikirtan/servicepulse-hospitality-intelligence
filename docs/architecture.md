# Architecture

ServicePulse is one Python backend, one React frontend and one database. The scheduler
uses the same backend code in a separate process.

## Pipeline

A run syncs one business date.

1. **Lock.** A row in `pipeline_locks` allows one run at a time. It expires after 10
   minutes, so a crashed run cannot block later ones.
2. **Fetch and validate.** Each connector reads every page and converts the provider's
   fields to one internal format. An invalid record fails that provider's sync, so a total
   is never quietly short.
3. **Upsert.** Records are matched on provider and external ID.
4. **Record the outcome.** Each provider has its own transaction and `sync_runs` row, so
   one failure does not affect the others.
5. **Evaluate.** Alerts and the daily report are rebuilt. A missing required source marks
   the report incomplete.

A run for yesterday also fetches the next 14 days of bookings, because the briefing needs
today's expected covers.

## Code layout

| Path | Responsibility |
| --- | --- |
| `mock_providers/app/main.py` | Simulated provider APIs and failure controls |
| `backend/app/connectors/` | One connector per provider on a shared base class |
| `backend/app/schemas/` | Validation of provider payloads and API responses |
| `backend/app/pipelines/` | Run one date, upsert, replay failures |
| `backend/app/services/` | Metrics, alerts, reports, locks, reconciliation, monitoring |
| `backend/app/api/` | HTTP routes |
| `backend/app/cli.py`, `scheduler.py` | Commands and the nightly schedule |
| `backend/migrations/` | Alembic migrations |
| `frontend/src/` | Pages, components, hooks and API types |

## Data model

| Table | Holds | Unique by |
| --- | --- | --- |
| `locations` | Name, capacity, time zone | slug |
| `orders`, `refunds` | Toast sales | provider, external ID |
| `reservations` | OpenTable and Resy bookings | provider, external ID |
| `ad_performance` | Google and Meta campaigns | provider, campaign, date |
| `expenses` | QuickBooks expenses | provider, external ID |
| `sync_runs` | One row per provider per run | |
| `alerts` | Triggered rules and acknowledgements | rule, scope, date |
| `daily_reports`, `daily_report_statements` | The briefing | date |
| `pipeline_locks`, `scheduler_heartbeats` | Coordination and health | name |

Money is `NUMERIC(12,2)` and `Decimal`. Timestamps are UTC; business dates are London
dates.

## Where it runs

### Local, without Docker

Three processes and a SQLite file, useful for development. From the repository root,
after installing as described in the [README](../README.md#tests):

```bash
export DATABASE_URL="sqlite+pysqlite:///$PWD/local.db" DEMO_DATE=2026-03-29
export MOCK_BASE_URL=http://localhost:8100

uvicorn mock_providers.app.main:app --port 8100              # terminal 1, repository root
cd backend && alembic upgrade head && uvicorn app.main:app   # terminal 2
python scripts/seed_data.py                                  # terminal 3, repository root
cd frontend && npm run dev                                   # terminal 3, then open :5173
```

Set the variables in every terminal. In PowerShell, use `$env:NAME = "value"`.

### Docker Compose

```mermaid
flowchart TB
    Browser --> F["frontend: nginx, port 3000"]
    F -->|/api| B["backend: FastAPI, port 8000"]
    B --> P[("postgres")]
    B --> K["mock-providers, port 8100"]
    J["scheduler"] --> P
    J --> K
    Seed["seed, runs once"] --> P
    Seed --> K
```

The backend applies migrations when it starts. PostgreSQL's port is not published. The mock
service keeps its data in memory, so it needs seeding again after a restart.

### Proposed production

Nothing is deployed. A small, sensible first version would be:

- a managed PostgreSQL database with backups;
- the backend image run twice: the API, and exactly one scheduler;
- the frontend as static files behind HTTPS, on the same domain as the API;
- a login service in front of both;
- real connectors with credentials from a secret manager.

If manual syncs had to survive a restart, they would move from in-process background tasks
to a job queue. One nightly run for three sites does not need one.

## Security limits

What exists: input validation, parameterized queries, a non-root backend container,
passwords masked in logs, basic browser security headers, and no real credentials.

What is missing, and needed before any real use:

- authentication, user roles and an audit trail;
- HTTPS and rate limiting;
- protection for `/docs` and the write endpoints;
- a data retention policy, since real bookings contain personal data.
