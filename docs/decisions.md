# ServicePulse decisions

Short notes for choices where the PRD left room for interpretation. Each note
records what was chosen and why, so it can be explained in a review.

## Dates and demo clock

- **`DEMO_DATE=2026-03-29`** is "today" wherever it is set (Compose,
  `.env.example`, CI, tests). It is the Europe/London spring-forward day: clocks
  jump from 01:00 to 02:00 UTC, so the local day is 23 hours long. That makes
  daylight-saving mistakes visible in tests instead of only in production. When
  `DEMO_DATE` is unset, "today" is the real date in `TIMEZONE` (Europe/London);
  `Settings.demo_date` is therefore optional and defaults to `None`.
- **Orders run through yesterday.** `DEMO_DATE - 1` is the default Overview
  date because it is the latest day with complete POS data. A run for yesterday
  or later also syncs OpenTable for the next 14 days, because the nightly run only
  processes yesterday and the briefing still needs today's bookings. Toast and
  Google Ads return empty payloads for `DEMO_DATE`.
- **Business dates are Europe/London; timestamps are stored in UTC.** Each
  location carries `Europe/London` as its timezone. A connector rejects an
  order/reservation whose payload `business_date` does not match the London
  date derived from its UTC timestamp.
- **Revenue growth is N/A when the current date has no POS orders or the
  prior-week revenue is zero.** This avoids a fake `-100%` on `DEMO_DATE`,
  where orders have not happened yet. Alerts only fire on real comparisons.

## Capacity, covers and rates

- **Capacity is per service.** Each location's configured capacity is compared
  with lunch covers and with dinner covers separately. Expected covers are the
  summed party sizes of that date's non-cancelled reservations (`status !=
  'cancelled'`), split into lunch and dinner.
- **Refunds belong to the original order's business date.** Refunds are stored
  in their own table with a foreign key to the order; the normalized refund
  copies the order's `business_date`, even if the refund was processed a later
  day.
- **Group rates use summed numerators and denominators.** Group no-show rate is
  total no-shows / total eligible reservations; group ROAS is total attributed
  revenue / total spend. Location rates are never averaged.
- **No-show rate** is no-shows / (seated + no-show) reservations. Cancelled
  reservations are excluded from the denominator. A zero denominator returns
  `N/A` (`null` in JSON), never `0`.
- **Money is GBP, `NUMERIC(12,2)` / `Decimal`.** Net revenue = gross sales -
  discounts - refunds, excluding tax and tips. Attributed marketing revenue is
  kept separate from POS revenue.
- **Ad rows are unique by provider + campaign ID + business date.** Campaign
  IDs are unique per provider and belong to one location.

## Pipeline behaviour

- **One pipeline run at a time.** A `pipeline_locks` row named `pipeline` is
  inserted with `ON CONFLICT DO NOTHING` and a TTL of 10 minutes. A manual or
  scheduled run that cannot acquire it fails with `PipelineBusyError` (the API
  will map that to HTTP 409 when the manual-sync endpoint is added).
- **Each provider is its own transaction.** A connector failure rolls back that
  provider's URLs for the date, writes a `failed` `sync_runs` row after retries,
  and the pipeline continues with the other providers. A failed run keeps its
  error message and attempt count; history is never deleted.
- **Alerts are deduplicated by rule + scope + business date.** Re-running
  updates the observed value and explanation but never touches
  `acknowledged_at`. Alerts that stop triggering are not deleted in phase 1.
- **A report is incomplete when a required source's latest sync for that date
  is not a success.** A missing source or a final failed run both count, even
  if an earlier run that day succeeded; a later successful run (for example
  through replay) heals it. Required sources in phase 1 are
  `toast, opentable, google_ads`. Phase 4 adds `resy` and `meta_ads`; QuickBooks
  is informational (expenses are shown in sync history only), so it is not
  required for report freshness.
- **Daily reports are deterministic templates.** No LLM calls. Each statement
  stores its `metric_key`, optional numeric `metric_value`/unit and the text.
- **Retry policy:** up to 3 attempts for network errors, 429 and 5xx; exponential
  backoff from 0.25s (capped at 4s); `Retry-After` is respected when it is
  larger than the exponential delay. Other 4xx responses and schema validation
  errors fail immediately.
- **Mock fault control:** `POST /control/faults` on the mock provider service
  forces 429 or 500 for a provider. `times` is optional: omit it to fail every
  request until `DELETE /control/faults` (live failure demo), or set it to make
  the first N requests fail so a retry can recover.

## Seed data path

- **Fixtures live in the mock provider only.** `scripts/seed_data.py` generates
  a deterministic dataset and POSTs it to the mock provider's
  `/control/dataset`. It then backfills 90 days by calling the same pipeline
  the app uses (HTTP -> connector -> validation -> upsert). Nothing writes
  provider data directly to the database.
- **Locations are configuration, not seed metrics.** The three locations
  (Mayfair 120, Soho 85, Chelsea 65) are inserted by the initial Alembic
  migration and used as foreign-key reference data.
- **One intentional historical failure.** During seed backfill, Google Ads is
  forced to return 500 for `DEMO_DATE - 7` (after which the fault is cleared),
  leaving one failed connector run and an incomplete report for that date.
- **Demo scenarios are deterministic:** Soho's no-show rate is above 5% in the
  recent window (including yesterday); Chelsea's yesterday net revenue is
  scaled to about 70% of the same weekday last week (more than 15% down);
  Mayfair's today dinner covers exceed 120 while lunch stays below; Chelsea's
  Google Ads ROAS is below 2.0.

## CI and test infrastructure

- **CI has four jobs:** backend tests on a PostgreSQL 16 service, migrations
  against an empty PostgreSQL 16 database (`alembic upgrade head` then
  `alembic check`), frontend checks (lint, typecheck, tests, build), and a
  Docker Compose smoke test.
- **PostgreSQL tests use `TEST_DATABASE_URL`.** When that variable is set,
  `backend/tests/support.py` creates/drops the schema on PostgreSQL; otherwise
  tests use in-memory SQLite so they stay fast on a laptop. CI sets it, so the
  same suite runs against real PostgreSQL.
- **The Compose smoke test uses `BACKFILL_DAYS=14`.** It only needs yesterday to
  have data for the default overview check; 14 days includes the intentional
  failed Google Ads date and keeps CI quick.
- **Frontend tests use Vitest, jsdom and React Testing Library.** Tests import
  `describe`/`it`/`expect` explicitly from `vitest`; `src/test/setup.ts` loads
  jest-dom matchers and cleans up the DOM after each test.
- **Model indexes match the migration.** `Order`, `Reservation` and
  `AdPerformance` declare `index=True` on `location_id` so Alembic's autogenerate
  check reports no drift against `0001_initial`.

## Application and verification

- **Frontend uses only API values.** Relative `/api/v1/...` URLs; Vite proxies
  `/api` to the backend in dev, and nginx proxies `/api` to `backend:8000` in
  Docker. No metrics are hardcoded in React.
- **shadcn-style local components.** Button/Card/Badge primitives follow the
  shadcn pattern (Tailwind + `cn`) without running the shadcn CLI generator.
- **SQLite is the fast test database; PostgreSQL is the runtime database.**
  Models use portable SQLAlchemy types. Compose and `.env.example` target
  PostgreSQL. Tests can optionally point at Postgres through `TEST_DATABASE_URL`.
- **Docker runtime note:** the build machine used for phase 1 did not have
  Docker installed, so compose files were validated by inspection and the stack
  was exercised locally with the same services. Docker Compose execution is now
  verified by the CI `compose-smoke` job (including the `scheduler` service and
  the CLI).

## Scheduling and operations (Stage 2)

- **The scheduler is a separate Compose service** (`scheduler`) built from the
  backend image and running `python -m app.cli scheduler`. It uses a small
  standard-library loop rather than adding APScheduler, and computes the next
  run as 05:00 in `TIMEZONE` (Europe/London) using `zoneinfo`, so it stays at
  05:00 local across DST changes.
- **Scheduled runs process the day before "today".** Today is `DEMO_DATE` when
  set, otherwise the current date in `TIMEZONE`. The scheduler writes
  `trigger="schedule"`; the scheduler loop logs and skips a busy lock, and logs
  other failures without stopping the loop.
- **CLI commands:** `python -m app.cli run` (one run for the default business
  date, `trigger="manual"`), `backfill --from ... --to ...` (inclusive range,
  `trigger="backfill"`), `replay` (`trigger="replay"`) and `scheduler`. A
  `run`, `backfill` or `replay` exits with code 1 if any provider failed, code 2
  if the single-run lock is busy, and code 0 otherwise. A backfill continues
  through all dates even when one provider fails, and a lock conflict stops it
  (already committed dates stay committed; rerunning is idempotent).
- **Replay targets only unresolved failures.** A failed `sync_runs` row is
  unresolved when there is no later `success` row for the same provider and
  business date. `replay` reruns only those providers for those dates, then
  evaluates alerts and refreshes the daily report as a normal pipeline run
  does. A repeated failure is recorded as another failed run; a success heals
  the report status while keeping old failed history.
- **Replay plugs into the same pipeline contract:** every date still takes the
  `pipeline_locks` lock, respects bounded retries, writes per-provider sync
  runs, and upserts by provider/external ID so reruns cannot duplicate rows.
- **Seed script uses the same date helper.** With no `DEMO_DATE` and no
  `--demo-date`, `scripts/seed_data.py` uses the real `TIMEZONE` date as "today"
  instead of silently assuming 2026-03-29.

## API and background runs (Stage 3)

- **Read API:** `GET /api/v1/revenue`, `/reservations`, `/marketing`,
  `/reports/daily`, `/alerts`, `/integrations` and `/sync-runs` sit alongside the
  existing `/overview` and `/locations`. They default to
  `default_business_date(settings)` (the day before `DEMO_DATE`, or the real
  London date) and accept an explicit `business_date` filter. Revenue,
  reservations, marketing and alerts also accept a `location` slug; an unknown
  slug returns 404. Overview and locations keep their existing behavior.
- **Revenue exposes both the lunch/dinner service split and food versus beverage
  sales.** Orders carry `food_sales` and `beverage_sales` alongside gross sales,
  so `GET /api/v1/revenue` returns the split in its summary, service split,
  hourly buckets and location breakdown. Hourly revenue is bucketed by the
  local hour of `placed_at` in `TIMEZONE` (Europe/London); the daily trend
  covers the selected date and the previous 13 days. The spring-forward
  DST day is covered by tests showing 00:30 UTC in hour 0 and 01:30 UTC in
  hour 2, with hour 1 absent. In autumn 01:00 happens twice, and both hours are
  added to the hour-1 bucket, so the hourly total still equals the day total.
- **Reports are group-level.** `/reports/daily` is filtered by date only, not
  location, and returns 404 until a report exists. `POST /reports/generate`
  refreshes that date idempotently using the same deterministic template builder
  as the pipeline; statements keep `metric_key`, `metric_value`, `metric_unit`
  and `text`.
- **Alerts are listable and acknowledgeable.** `GET /alerts` filters by
  `business_date`, `location`, `severity` and `acknowledged`; unknown locations
  return 404. `POST /alerts/{id}/acknowledge` sets `acknowledged_at` once and
  returns the existing timestamp on repeated calls; unknown IDs return 404.
  The existing deduplication by rule + scope + business date is unchanged.
- **Integrations and sync runs expose post-run state.** `/integrations` reports
  required sources, each source's latest run and last successful sync, and data
  warnings derived from the same latest-outcome freshness used by overview and
  reports. `/sync-runs` lists runs newest first with date, provider, status and
  `run_group_id` filters.
- **Manual sync is best-effort FastAPI BackgroundTasks, not a durable queue.**
  `POST /api/v1/sync-runs` validates the date, acquires the pipeline lock under a
  new `run_group_id` before returning 202, and returns 409 without scheduling
  work when the lock is busy. The background task runs the full pipeline with
  that same `run_group_id` and `lock_owned=True`; the background wrapper owns
  and releases the lock exactly once in its `finally` block, while `run_pipeline`
  acquires/releases only when it is called without a pre-owned lock. Provider
  failures are recorded as failed `sync_runs` rows and remain visible through
  `/sync-runs` and `/integrations`; reports and alerts are refreshed after the
  provider steps. Because this is in-process background work, a process restart
  or crash after the 202 response can lose the accepted run; there is no durable
  retry queue, and the lock TTL is the recovery bound. A restart can leave the
  run to be retried with another POST or the CLI.

## Hardening: food/beverage sales and abandoned runs

- **Food and beverage amounts are required on new Toast orders.** The Toast
  payload requires `food_sales` and `beverage_sales`, each a non-negative
  two-decimal amount, and validates that `food_sales + beverage_sales` equals
  `gross_sales` exactly in `Decimal` arithmetic. A missing, negative or
  mismatched amount is rejected by connector validation; it is never defaulted
  to zero. The deterministic generator splits every generated order the same
  way, including Chelsea's scaled revenue-dip orders.
- **Migration `0002_food_beverage` adds nullable columns and does not backfill.**
  Existing orders predate split reporting and there is no trustworthy source
  for their food/beverage mix, so their two columns remain `NULL` rather than
  being invented. A later pipeline sync of those dates overwrites the row with
  validated provider values. Until then, revenue aggregates return `null` for
  food or beverage whenever no orders exist or any contributing order is
  unknown; partial sums are never presented as complete totals.
- **Expired locks recover abandoned running syncs.** When `acquire_lock`
  reclaims a `pipeline` lock whose `expires_at` is at or before the current
  time, it marks only `SyncRun` rows with that expired lock owner's
  `run_group_id` and `status = "running"` as `failed`, setting `finished_at`,
  `duration_ms` and the error
  `Abandoned: pipeline lock expired before the run completed`. Completed runs
  with the same owner, and running runs belonging to other groups, are left
  untouched. The expired lock is then removed and the new owner attempts the
  atomic insert. If the new insert loses a race, the other run still owns the
  lock and the newly marked failures remain accurate history.
- **Each provider's `running` row is committed before fetching starts.** Without
  that commit a killed process would roll the row back and leave nothing to mark
  as failed. The same row is then updated to `success` or `failed`. If a run is
  interrupted but still releases its lock (Ctrl+C), `release_lock` marks its
  unfinished rows as failed straight away. Freshness ignores `running` rows, so a
  re-sync in progress does not make existing data look stale.
- **Alert rules are strict comparisons.** Exactly 15% down, exactly 5% no-shows,
  exactly 2.0 ROAS or exactly full capacity does not trigger. `test_alerts.py`
  checks each rule at and just past its threshold; `test_pipeline.py` checks that
  the demo dataset triggers all five: Chelsea revenue decline and marketing
  inefficiency and Soho no-shows (yesterday), Mayfair dinner pressure
  (`DEMO_DATE`), and the Google Ads failure (`DEMO_DATE - 7`).

## Dashboard and morning briefing (Stage 4)

- **Filters live in the URL** (`?date=&location=`), so they survive navigation,
  reloads and sharing. React Router provides the routes. No client state library
  is used: one `useApi` hook covers loading, refresh and errors for every page.
- **Old figures are never shown under a new filter.** If a refresh of the same
  URL fails, the loaded figures stay with a warning. If a different date or
  location fails, the page shows the error instead.
- **A briefing for date D is read on the morning of D+1.** It reports D's
  performance, D+1's expected covers and D+1's capacity alerts. Expected covers
  are N/A, not zero, when no reservations are synced for D+1. Each run also
  refreshes the previous day's briefing, because it quotes this day's covers.
- **Recovered connector failures stay in the briefing as history** ("Since
  recovered") but no longer produce a replay action.
- **The briefing is group-level.** The location filter hides statements about
  other locations; group statements stay visible. Integrations ignores the
  location filter because syncs are group-wide.
- **Manual sync polls real rows.** The page polls `/sync-runs` for the returned
  `run_group_id` and only reports success once every provider row has finished.
- **Colours:** teal for actions and charts, indigo for a second series, amber and
  red only for warnings. A revenue fall is red only past the 15% alert threshold.

## Remaining providers (Stage 5)

- **Each provider keeps its own field names.** Resy sends `venue`, `num_seats` and
  statuses such as `finished`; Meta sends `amount_spent` and `purchase_value`. The
  connector translates them, so metrics never need to know the provider.
- **Shared fetch, separate mapping.** Resy and OpenTable share
  `ReservationConnector`; Meta Ads and Google Ads share `AdsConnector`. Each
  subclass only defines its path and field mapping.
- **`resy` and `meta_ads` are now required sources; `quickbooks` is not.** Resy
  bookings count towards covers, no-shows and capacity, and Meta spend counts
  towards ROAS, so a missing one makes the report incomplete. Expenses are stored
  in the new `expenses` table and visible in sync history, but no KPI uses them. A
  QuickBooks failure still raises an integration alert.
- **Bookings from the two platforms are added together.** They are treated as
  different guests; the same party booking on both would be counted twice.
- **Campaigns are identified by provider and campaign ID**, so equal IDs on two ad
  platforms stay separate rows.
- **The marketing trend leaves a gap when a required ad platform never synced that
  day.** Showing only the other platform's spend would look like a real fall. The
  figures for a selected incomplete date are still shown, under the incomplete
  data banner.
- **New demo data uses its own random streams**, so Toast, OpenTable and Google Ads
  data and all five alert scenarios are unchanged.
- **Older databases need the new providers' history.** The seed script now backfills
  again if any provider has no sync for yesterday; this is safe because every write
  is an upsert.

## Data quality and reconciliation (Stage 6)

- **Impossible records are rejected.** Besides the earlier checks (schema, currency,
  location, London date, duplicate IDs), a refund cannot predate its order,
  discounts or refunds cannot exceed gross sales, and clicks cannot exceed
  impressions.
- **One bad record fails that provider's sync for the date.** Nothing from the batch
  is saved, so totals are never quietly short. The other providers continue, and the
  failure shows in the sync history, alerts and briefing.
- **`python -m app.cli reconcile --from A --to B` is a read-only check.** For each
  date and provider it reports a missing successful sync, a different record count or
  a different total. It exits with 1 if it finds anything. On the seeded demo data it
  reports one issue: the deliberate Google Ads failure.
- **Records deleted at the provider are not deleted here.** Upserts only add or
  update, so reconcile reports the difference for a person to investigate. (Refunds
  are the exception: they are replaced with their order.)

## Security and observability (Stage 7)

- **All settings come from environment variables.** A test checks that
  `.env.example` and `docker-compose.yml` list every setting. The committed
  `servicepulse` database password is a demo value for the local container, whose
  port is not published.
- **Logs are JSON, one object per line**, written to stderr. Each provider sync logs
  `run_id`, `provider`, `business_date`, `status`, `duration_ms`, `record_count`,
  `attempts` and `error`; the same `run_id` is in `sync_runs.run_group_id`. Uvicorn's
  access log keeps its own plain format.
- **Passwords inside URLs are masked** in log lines and stored sync errors, and
  `Settings` does not print `DATABASE_URL`.
- **The scheduler writes a heartbeat to the database every 60 seconds.** It runs in a
  separate container, so the API can only see it through the database. The heartbeat
  has its own thread, so a long sync does not look like a dead scheduler. After three
  minutes of silence it is `stale`.
- **A heartbeat proves the process is alive, not that syncs succeed.** The Integrations
  page therefore also shows the last run and the last run without failures.
- **There is no login.** Anyone who can reach the API can start a sync or acknowledge
  an alert, which is acceptable only for a local demo with simulated data.
