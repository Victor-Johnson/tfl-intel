# ADR 005: Rebuild the marts in full on every run

## Status

Accepted, December 2026.

## Context

Every five minutes the pipeline copies raw history from Postgres to DuckDB and
rebuilds every dbt model. Incremental models would do less work, but would need
rules for replays, late rows, and changed definitions.

Measured on 16 November 2026, over 145 successful runs:

| Step | Median | 95th percentile |
|---|---|---|
| Ingest | 1.7 s | 3.3 s |
| Snapshot to DuckDB | 1.9 s | 3.3 s |
| dbt build and tests | 5.6 s | 9.6 s |

A run took about 10 seconds of a 300-second interval, on 113,531 raw rows.

## Decision

Keep the full rebuild. Stop copying `raw_payload`, which no model reads. A
fresh snapshot with all marts is 28 MB; the file it replaces was 298 MB.

## Consequences

- Changing a definition rewrites all history on the next run. ADR 004 needed
  no backfill.
- Work grows with history. Full collection adds about 5,800 rows a day, or
  2.1 million a year.
- Revisit when a run regularly exceeds 60 seconds.
