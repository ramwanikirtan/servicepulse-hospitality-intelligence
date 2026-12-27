# Deployment guide

ServicePulse has not been deployed. Docker Compose runs the complete demo; the rest of this
guide lists what a real deployment would need.

**Do not expose the app publicly as it is.** It has no login. See the
[security limits](architecture.md#security-limits).

## Environment variables

`.env.example` lists every setting with its default. These matter most:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL, for example `postgresql+psycopg://user:password@host:5432/db` |
| `MOCK_BASE_URL` | Address of the provider service |
| `DEMO_DATE` | Fixes "today". See the note below |
| `TIMEZONE` | Business time zone, `Europe/London` |
| `REQUIRED_SOURCES` | Providers that a complete report needs |
| `CORS_ORIGINS` | Other origins allowed to call the API from a browser |
| `LOG_LEVEL` | `INFO` by default |
| `PIPELINE_LOCK_TTL_SECONDS` | Longest a run may hold the lock. Keep it above the slowest run |

Compose always sets `DEMO_DATE`. Outside Compose, leave it unset to use the real date.

## Migrations

The backend container runs `alembic upgrade head` before it starts. To run it yourself:

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
```

With several API containers, run migrations as one separate step before the rollout, so that
they do not race. Back up the database first. Migration 0002 left food and beverage sales
empty for older orders, because the split cannot be worked out afterwards; syncing those
dates again fills it in.

## Secrets

- Never commit `.env`; Git and the Docker build both ignore it.
- The `servicepulse` database password is for the local container only. Use a generated one
  anywhere else.
- Keep production secrets in the host's secret manager and pass them as environment
  variables.
- Log lines and stored sync errors mask passwords inside URLs. Do not log other secrets.

## Monitoring

| Check | How |
| --- | --- |
| API and database | `GET /health` returns 200, or 503 if the database is unavailable |
| Scheduler | `python -m app.cli scheduler-health` exits with 0 when healthy |
| Last run and last success | `GET /api/v1/jobs/status`, or the Integrations page |
| Data completeness | `python -m app.cli reconcile --from A --to B` exits with 1 on a difference |

Logs are JSON, one object per line. To follow a run, filter by `run_id`, which is also
`run_group_id` in the API:

```json
{"event": "provider_sync_finished", "level": "ERROR", "run_id": "3da3d410-…", "provider": "google_ads", "business_date": "2026-03-28", "status": "failed", "duration_ms": 810, "record_count": 0, "error": "google_ads: HTTP 500 after 3 attempts"}
```

Useful alarms would be `/health` failing, the scheduler being unhealthy, and no fully
successful run in the last 26 hours. No alerting service is connected.

## Before going live

- [ ] Add authentication and HTTPS
- [ ] Replace the mock connectors, with credentials from a secret manager
- [ ] Use a managed database, and test restoring a backup
- [ ] Run exactly one scheduler
- [ ] Unset `DEMO_DATE` and do not run the `seed` or `mock-providers` services
