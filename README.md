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

This is a portfolio project; more complete setup, architecture and demo
documentation will be added as the remaining stages are completed.
