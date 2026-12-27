# Changelog

Notable changes, newest first. No version has been released yet.

## Unreleased

### Added

- Documentation: architecture, KPI definitions, deployment, recovery and a demo script.
- Structured JSON logs, a scheduler heartbeat, a job status API and a "Nightly sync" panel.
- A `reconcile` command that compares the database with every source.
- Resy, Meta Ads and QuickBooks connectors, and an `expenses` table.
- Dashboard pages for the morning briefing, revenue, reservations, marketing, alerts and
  integrations, with shared date and location filters.
- API endpoints for every page, report generation, alert acknowledgement and manual syncs.
- Food and beverage sales.
- A nightly scheduler, and commands to run, backfill and replay syncs.
- Continuous integration with PostgreSQL tests, migration checks and a Compose smoke test.
- The first version: Toast, OpenTable and Google Ads, the pipeline, alerts and an Overview.

### Changed

- Resy and Meta Ads are now required for a complete daily report.
- Records that cannot be right are rejected, such as a refund larger than its order.

### Fixed

- A sync that crashes or is interrupted is now marked as failed instead of disappearing.
- The briefing now includes today's expected covers after a normal nightly run.
- The marketing trend shows a gap, not a false drop, when an ad platform was not synced.
- Sync times are sent with a time zone, so browsers no longer show them an hour out.
