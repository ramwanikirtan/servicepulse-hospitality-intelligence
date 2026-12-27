# Demo script

About seven minutes. Start with `docker compose up --build` and open
<http://localhost:3000>. The figures below are for the unchanged demo data.

## 1. Yesterday at a glance (1 minute)

Open **Overview**.

- "Yesterday" is Saturday 28 March 2026. Net revenue was **£8,184** from **218** guests,
  1.2% down on the previous Saturday.
- "The top line looks steady, but Chelsea is **30% down** and Soho is up."
- Point out the **Demo data** label and the last sync time.

## 2. Soho's no-shows (1 minute)

Choose **Soho** in the location filter.

- The no-show rate is **20%**: 4 of 20 eligible bookings, against a 5% threshold.
- Open **Alerts** to see the observed value beside the threshold, then acknowledge it.
- "Cancelled bookings are left out, because nobody was expected."

## 3. The morning briefing (1 minute)

Set the filter back to **All locations** and open **Morning briefing**.

- Mayfair expects **143** guests for dinner today, with **120** seats.
- Follow **View data** beside a statement to the page behind it.
- "It is built from templates, not a language model, so every sentence comes from a stored
  metric."

## 4. A provider fails (2 minutes)

Make Google Ads return errors:

```bash
curl -X POST http://localhost:8100/control/faults \
  -H "Content-Type: application/json" \
  -d '{"provider": "google_ads", "status_code": 500}'
```

In PowerShell:

```powershell
Invoke-RestMethod http://localhost:8100/control/faults -Method Post -ContentType application/json -Body '{"provider": "google_ads", "status_code": 500}'
```

Open **Integrations** and press **Sync 28 Mar**.

- Google Ads fails after three attempts, the other five succeed, and the
  "Incomplete data" banner appears.
- "One failure doesn't stop the rest, and the app never pretends the data is complete."

## 5. Recovery without duplicates (1 minute)

Note the net revenue on the Overview, clear the fault and sync again:

```bash
curl -X DELETE http://localhost:8100/control/faults
```

In PowerShell: `Invoke-RestMethod http://localhost:8100/control/faults -Method Delete`

- The banner goes, and the failed run stays in the history.
- Net revenue has not changed, although the date has now been synced several times.

Prove it against the sources. The expected answer is `0 issue(s) found`:

```bash
docker compose exec backend python -m app.cli reconcile --from 2026-03-28 --to 2026-03-28
```

## 6. Under the hood (1 minute)

- API documentation: <http://localhost:8000/docs>
- The [latest CI run](https://github.com/ramwanikirtan/servicepulse-hospitality-intelligence/actions):
  tests on PostgreSQL, migrations, frontend checks and a full Compose start.
- Close with the [limitations](../README.md#limitations): simulated providers, no login, not
  deployed.
