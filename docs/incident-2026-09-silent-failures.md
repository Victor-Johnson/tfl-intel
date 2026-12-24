# Incident: three silent pipeline failures, September to November 2026

**Environment:** local Docker Compose stack, before any public deployment.
**Impact:** the status DAG had no successful run between 12 September and
16 November. Status history is missing from 23 October to 16 November, and
from 17 November onward. TfL's API only reports the current state, so those
observations cannot be backfilled.
**Detection:** none at the time. The full picture was found on 24 December
while preparing the first production release.

All times are UTC and come from Airflow's metadata database, task logs, and
`raw.tfl_line_status_observations`.

## What happened

| | Period | Failing step | Effect |
|---|---|---|---|
| 1 | 12 Sep 11:42 to 23 Oct 12:02 | `publish_bi_marts`, 4,978 failed tasks | Ingestion and dbt kept working. The BI copy was never published. |
| 2 | 23 Oct 12:07 to 16 Nov 11:57 | `ingest_line_status`, 4,141 failed tasks | Nothing collected for 24 days. |
| 3 | From 17 Nov 00:00 | Airflow scheduler | No runs at all. |

### 1. New script, old image

Every sampled log ends with `No module named 'tfl_intel.analytics'`. Compose
mounts `scripts/` from the working tree, but the Python package is baked into
the Airflow image. The new publishing script appeared immediately; the module
it imports did not, because the image had not been rebuilt.

### 2. Password file and database disagreed

Sampled logs show `password authentication failed for user "tfl_intel"`.
Postgres applies `POSTGRES_PASSWORD_FILE` only when it creates a new volume,
so changing the file later does not change the role's password. What changed
the file, or which volume was attached, was not recorded.

### 3. The scheduler could not create the next day's log folder

The scheduler container was recreated at 19:02 on 16 November as user 1000.
The log volume still belonged to user 50000. That day's folder was
group-writable, so runs continued. Its parent was not, so creating the
`2026-11-17` folder was denied. The last run finished at midnight, and the
container has restarted with `PermissionError` since. The timing and
permissions fit this cause; the original midnight log line was not kept.

## Why nobody noticed

- Failures were visible only in the Airflow interface, which nobody watched.
- The dashboard's stale-data warning also needs somebody to open the page.
- During failure 1 the served data stayed fresh, so every visible sign was
  healthy while each DAG run was marked failed.

## What changed

| Change | Covers |
|---|---|
| `.github/workflows/monitor.yml` checks readiness and data age from outside the host and fails when data is over 30 minutes old | 2, 3, and the host being down |
| `duckdb-permissions` now also sets ownership of the Airflow log volume, before Airflow starts | 3 |
| Production bootstrap always runs `up --build`, so the scripts and the image come from the same commit | 1 |

The ownership fix was reproduced on a throwaway volume: user 1000 was denied
before it and could create the folder after it.

## Still open

- The monitor would **not** catch failure 1, because it checks served API data,
  not the BI copy. Metabase shows its own data age, but nothing alerts on it.
- GitHub can delay scheduled workflows, and disables them after 60 days
  without repository activity. This is adequate for a portfolio project, not
  an on-call system.
