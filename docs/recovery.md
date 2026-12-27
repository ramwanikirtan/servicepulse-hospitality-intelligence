# Recovery guide

Every sync can be repeated safely: records are updated, not duplicated, and alert
acknowledgements are kept.

With Compose running, start each command below with `docker compose exec backend`.

## A provider failed

The dashboard shows an "Incomplete data" banner, and the Integrations page shows the error.

1. Read the error on the Integrations page or in the logs.
2. When the provider is working again, retry everything that is still failing:

   ```bash
   python -m app.cli replay
   ```

3. Check that the banner has gone. The failed run stays in the history.

`replay` exits with 1 if a provider still fails.

| Error | Meaning | What to do |
| --- | --- | --- |
| `HTTP 500 after 3 attempts` | The provider is down | Wait, then replay |
| `HTTP 429 after 3 attempts` | Too many requests | Wait longer, then replay |
| `network error … after 3 attempts` | Timeout or no connection | Check `MOCK_BASE_URL` and the network |
| `HTTP 4xx` | The request was refused; not retried | Check the connector's request |
| `invalid at …`, `duplicate …`, `does not match …` | Bad data; nothing was saved | Fix the data at the source, then replay |
| `Abandoned: …` or `Interrupted: …` | The process stopped during the run | Backfill that date, because later providers may not have started |

## Dates are missing or wrong

Find the differences, load the range, then check again:

```bash
python -m app.cli reconcile --from 2026-03-01 --to 2026-03-28
python -m app.cli backfill --from 2026-03-01 --to 2026-03-28
python -m app.cli reconcile --from 2026-03-01 --to 2026-03-28
```

If the database still has *more* records than the source, the provider has probably deleted
some. ServicePulse does not delete them automatically, so check before removing anything.

## The nightly run did not happen

`python -m app.cli scheduler-health` shows whether the scheduler is alive.

```bash
docker compose ps scheduler
docker compose logs --tail 50 scheduler
docker compose restart scheduler
docker compose exec backend python -m app.cli run      # yesterday
```

The scheduler does not catch up on nights it missed. Use `backfill` for older dates.

## Common problems

**"Another pipeline run is already in progress" (HTTP 409, or exit code 2).** Wait for that
run to finish. If it crashed, its lock expires within 10 minutes; the next run then marks the
old one as failed and continues.

**A manual sync was accepted but never finished.** The API probably restarted. Start the sync
again once the lock has expired.

**Syncs succeed with zero records after a restart.** The mock providers keep their data in
memory. Load it again; stored figures are not affected:

```bash
docker compose run --rm seed
```

**A figure shows N/A.** The data has not been synced, or the figure cannot be calculated, for
example ROAS with no spend. Check the banner and the Integrations page.

**The dashboard cannot load.** Check <http://localhost:8000/health>, then
`docker compose logs backend`.

**Start again from nothing.** This deletes all local data:
`docker compose down -v`, then `docker compose up --build`.
