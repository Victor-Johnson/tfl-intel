-- Refresh the DuckDB raw snapshot from Postgres.
-- Connection details come from libpq environment variables:
-- PGHOST, PGPORT, PGDATABASE, PGUSER, and PGPASSWORD.

INSTALL postgres;
LOAD postgres;

ATTACH '' AS pg_db (TYPE postgres, READ_ONLY);

CREATE SCHEMA IF NOT EXISTS raw_snapshot;
CREATE SCHEMA IF NOT EXISTS intermediate;
CREATE SCHEMA IF NOT EXISTS analytics;

-- Postgres remains the source of truth; these tables are disposable copies.
-- raw_payload stays in Postgres: no model reads it and it dominates the copy.
CREATE OR REPLACE TABLE raw_snapshot.pipeline_runs AS
SELECT
    ingestion_run_id,
    source_name,
    source_endpoint,
    started_at,
    finished_at,
    status,
    records_received,
    records_inserted,
    records_rejected,
    error_message
FROM pg_db.raw.pipeline_runs;

CREATE OR REPLACE TABLE raw_snapshot.tfl_line_status_observations AS
SELECT
    observation_id,
    ingestion_run_id,
    line_id,
    line_name,
    mode_name,
    status_severity,
    status_description,
    reason,
    observed_at,
    ingested_at
FROM pg_db.raw.tfl_line_status_observations;

CREATE OR REPLACE TABLE raw_snapshot.tfl_lines AS
SELECT
    line_id,
    line_name,
    mode_name,
    created_source_at,
    modified_source_at,
    source_endpoint,
    ingested_at
FROM pg_db.raw.tfl_lines;

CREATE OR REPLACE TABLE raw_snapshot.tfl_status_severity_codes AS
SELECT
    severity_level,
    mode_name,
    description,
    source_endpoint,
    ingested_at
FROM pg_db.raw.tfl_status_severity_codes;
