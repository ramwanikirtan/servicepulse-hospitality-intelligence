# ServicePulse

[![CI](https://github.com/ramwanikirtan/servicepulse-hospitality-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/ramwanikirtan/servicepulse-hospitality-intelligence/actions/workflows/ci.yml)

ServicePulse is an operations dashboard for a small group of London restaurants.
It pulls sales, bookings, ad spend and expenses from six provider APIs every night,
checks and stores the data, and tells a manager each morning how yesterday went, what
needs attention and whether any figures are incomplete.

**All providers are simulated.** A local mock service stands in for Toast, OpenTable,
Resy, Google Ads, Meta Ads and QuickBooks. The restaurants and figures are fictional.

**No login or demo credentials are needed.** The app is a local demo and has no user
accounts; see [Limitations](#limitations).

**51-second demo:**

![ServicePulse demo: yesterday's results, the morning briefing, and a failed data source recovering](docs/images/demo.gif)

[Download the video with sound](demo_video/servicepulse_demo_video.mp4?raw=true) (MP4, 3.3 MB)

![Overview page](docs/images/overview.png)

## Quick start

You need Docker with Compose.

```bash
git clone https://github.com/ramwanikirtan/servicepulse-hospitality-intelligence.git
cd servicepulse-hospitality-intelligence
docker compose up --build
```

The first start runs the migrations and loads 90 days of demo data before the dashboard
starts, so allow a few minutes. Then open:

| Address | What it is |
| --- | --- |
| <http://localhost:3000> | Dashboard |
| <http://localhost:8000/docs> | API documentation |
| <http://localhost:8100/docs> | Mock provider APIs and failure controls |

No `.env` file is needed. Copy `.env.example` to `.env` only to change a setting. The
demo's "today" is fixed at 29 March 2026, the day the clocks go forward in London.

To stop and delete the demo data: `docker compose down -v`.

## How it works

```mermaid
flowchart LR
    M["Mock provider APIs"] -->|HTTP, pages, retries| C["Connectors<br/>validate and normalize"]
    C -->|upsert| D[("PostgreSQL")]
    S["Scheduler<br/>05:00 London"] --> C
    U["Manual sync, CLI"] --> C
    D --> V["Metrics, alerts, briefing"]
    V --> A["FastAPI"]
    A --> R["React dashboard"]
```

1. A **connector** per provider fetches every page for a date, retries temporary errors
   and rejects invalid records.
2. Records are **upserted** by provider and external ID, so running a date again never
   creates duplicates.
3. Alerts and the **morning briefing** are rebuilt from the stored data.
4. If one provider fails, the others still load, and the report is marked **incomplete**.

More detail: [architecture](docs/architecture.md) and
[design decisions](docs/decisions.md).

Built with Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16, React, TypeScript,
Vite, Tailwind CSS, Recharts, Docker Compose and GitHub Actions.

## Dashboard

| Page | What it shows |
| --- | --- |
| Overview | Net revenue, covers, average spend, no-show rate, trend, locations |
| Morning briefing | Summary, recommended actions and freshness; every statement names its metric |
| Revenue | Daily and hourly trends, food vs beverage, discounts, refunds, locations |
| Reservations | Expected covers, statuses, time slots, no-shows, booking sources |
| Marketing | Spend, clicks, impressions, attributed revenue, ROAS, campaigns |
| Alerts | Severity, observed value, threshold and acknowledgement |
| Integrations | Provider health, scheduler status, run history, retries, manual sync |

Date and location filters apply across the pages.

![Morning briefing](docs/images/briefing.png)
![Integrations page after a simulated Google Ads failure](docs/images/integrations-failure.png)

To see it in action, follow the [demo script](docs/demo-script.md).

## Connectors

| Provider | Data | Needed for a complete daily report |
| --- | --- | --- |
| Toast | Orders and refunds | Yes |
| OpenTable | Reservations | Yes |
| Resy | Reservations | Yes |
| Google Ads | Campaign performance | Yes |
| Meta Ads | Campaign performance | Yes |
| QuickBooks | Expenses | No, stored for information only |

Every connector uses pagination, a timeout, and up to three attempts for network errors,
429 and 5xx responses, with increasing waits.

## KPIs and alerts

| KPI | Definition |
| --- | --- |
| Net revenue | Gross sales less discounts and refunds, excluding tax and tips |
| Average spend per guest | Net revenue / guest covers from the till |
| No-show rate | No-shows / bookings that were seated or no-shows |
| ROAS | Revenue credited by the ad platforms / ad spend |
| Revenue growth | Change from the same weekday last week |

Missing data and zero denominators show as N/A, never as zero. Alerts fire for revenue
more than 15% down, no-shows above 5%, ROAS below 2.0, bookings above capacity, and failed
syncs. See [all definitions](docs/kpi-definitions.md).

## Demo data

The seed creates 90 days for Mayfair (120 seats), Soho (85) and Chelsea (65) with a fixed
random seed, then loads it through the real pipeline. It includes one failed Google Ads
sync (22 March), high no-shows in Soho, falling revenue and weak ads in Chelsea, and an
overbooked dinner in Mayfair.

Docker Compose seeds automatically. To load everything again safely:

```bash
docker compose run --rm seed python /srv/servicepulse/scripts/seed_data.py --force
```

## Pipeline commands

Run these with `docker compose exec backend python -m app.cli <command>`.

| Command | What it does |
| --- | --- |
| `run` | Sync yesterday |
| `backfill --from YYYY-MM-DD --to YYYY-MM-DD` | Sync every date in the range |
| `replay` | Retry every sync whose latest attempt failed |
| `reconcile --from YYYY-MM-DD --to YYYY-MM-DD` | Compare the database with the sources, read-only |
| `scheduler` | Run the nightly scheduler (its own Compose service) |
| `scheduler-health` | Report whether the scheduler is alive |

## Tests

```bash
# Backend: from backend/, with Python 3.12+
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check .
python -m pytest --cov=app

# Frontend: from frontend/, with Node 22
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

Backend tests use in-memory SQLite by default. CI runs them on PostgreSQL, checks the
migrations on an empty database, and starts the whole Compose stack.

## Limitations

- **Every integration is a mock.** The field names are simplified, and there is no OAuth
  or webhook handling.
- **There is no authentication.** Anyone who can reach the API can start a sync or
  acknowledge an alert, so it should not be exposed to the internet as it is.
- **Manual syncs are best effort.** They run inside the API process, so a restart can lose
  one that was accepted. Start it again if that happens.
- **Bookings are not matched across platforms.** A party that books on both OpenTable and
  Resy counts twice.
- **Expenses are stored but not reported.** No profit figure is calculated.
- **Not deployed.** The [deployment guide](docs/deployment.md) is a proposal.

## Documentation

- [Architecture](docs/architecture.md)
- [KPI definitions](docs/kpi-definitions.md)
- [Deployment guide](docs/deployment.md)
- [Recovery guide](docs/recovery.md)
- [Demo script](docs/demo-script.md)
- [Design decisions](docs/decisions.md)
- [Changelog](CHANGELOG.md)
