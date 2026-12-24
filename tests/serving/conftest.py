from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import duckdb
import pytest
from httpx import ASGITransport, AsyncClient

from tfl_intel.serving.app import app
from tfl_intel.serving.config import get_settings


@pytest.fixture
def test_duckdb_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    db_path = tmp_path / "tfl_intel_test.duckdb"

    with duckdb.connect(str(db_path)) as conn:
        conn.execute("CREATE SCHEMA raw_snapshot")
        conn.execute("CREATE SCHEMA analytics")
        conn.execute(
            """
            CREATE TABLE raw_snapshot.tfl_line_status_observations (
                observation_id TEXT,
                line_id TEXT,
                line_name TEXT,
                status_description TEXT,
                status_severity INTEGER,
                reason TEXT,
                observed_at TIMESTAMP,
                ingested_at TIMESTAMP,
                ingestion_run_id TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO raw_snapshot.tfl_line_status_observations VALUES
            (
                'obs-2',
                'central',
                'Central',
                'Minor Delays',
                9,
                'Synthetic signal failure.',
                TIMESTAMP '2026-07-06 10:05:00',
                TIMESTAMP '2026-07-06 10:05:10',
                'run-2'
            ),
            (
                'obs-1',
                'central',
                'Central',
                'Good Service',
                10,
                NULL,
                TIMESTAMP '2026-07-06 10:00:00',
                TIMESTAMP '2026-07-06 10:00:10',
                'run-1'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.current_line_status AS
            SELECT
                line_id,
                line_name,
                'tube' AS mode_name,
                status_description,
                status_severity,
                'unplanned' AS status_category,
                reason,
                observed_at,
                ingestion_run_id
            FROM raw_snapshot.tfl_line_status_observations
            WHERE observation_id = 'obs-2'
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.line_status_summary AS
            SELECT
                line_id,
                line_name,
                status_description,
                status_severity,
                COUNT(*) AS observation_count,
                MIN(observed_at) AS first_observed_at,
                MAX(observed_at) AS last_observed_at
            FROM raw_snapshot.tfl_line_status_observations
            GROUP BY
                line_id,
                line_name,
                status_description,
                status_severity
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.pipeline_freshness (
                ingestion_run_id TEXT,
                status TEXT,
                started_at TIMESTAMP,
                finished_at TIMESTAMP,
                records_received INTEGER,
                records_inserted INTEGER,
                latest_success_finished_at TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.pipeline_freshness VALUES (
                'run-2',
                'success',
                TIMESTAMP '2026-07-06 10:05:00',
                TIMESTAMP '2026-07-06 10:05:20',
                11,
                11,
                current_timestamp - interval '4 minutes'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.dim_line AS
            SELECT DISTINCT
                line_id,
                line_name,
                'tube' AS mode_name,
                NULL::TIMESTAMP AS created_source_at,
                NULL::TIMESTAMP AS modified_source_at,
                MIN(observed_at) OVER () AS first_observed_at,
                MAX(observed_at) OVER () AS last_observed_at,
                FALSE AS has_reference_metadata
            FROM raw_snapshot.tfl_line_status_observations
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.dim_line
            SELECT 'victoria', 'Victoria', * EXCLUDE (line_id, line_name)
            FROM analytics.dim_line
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.dim_status_severity (
                severity_level INTEGER,
                description TEXT,
                mode_name TEXT,
                is_disrupted BOOLEAN,
                disruption_priority INTEGER,
                first_observed_at TIMESTAMP,
                last_observed_at TIMESTAMP,
                reference_ingested_at TIMESTAMP,
                has_reference_metadata BOOLEAN
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.dim_status_severity VALUES
                (10, 'Good Service', 'tube', FALSE, 0,
                 TIMESTAMP '2026-07-06 10:00:00',
                 TIMESTAMP '2026-07-06 10:05:00', NULL, FALSE),
                (9, 'Minor Delays', 'tube', TRUE, 70,
                 TIMESTAMP '2026-07-06 10:00:00',
                 TIMESTAMP '2026-07-06 10:05:00', NULL, FALSE)
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.line_disruption_hourly AS
            SELECT
                CAST(day AS DATE) AS service_date,
                line_id,
                line_name,
                'tube' AS mode_name,
                CAST(strftime(day, '%w') AS INTEGER) AS weekday_index,
                CAST(hour AS INTEGER) AS hour_of_day,
                12 AS observation_count,
                CASE WHEN hour = 3 THEN 0 ELSE 12 END
                    AS operating_observation_count,
                CASE WHEN line_id = 'central' AND hour = 14
                    AND strftime(day, '%w') IN ('0', '6') THEN 12 ELSE 0 END
                    AS planned_closure_observation_count,
                CASE WHEN line_id = 'central' AND hour = 8 THEN 9 ELSE 0 END
                    AS disrupted_observation_count
            FROM (VALUES ('central', 'Central'), ('victoria', 'Victoria'))
                AS lines(line_id, line_name),
                range(TIMESTAMP '2026-06-01', TIMESTAMP '2026-07-06',
                    INTERVAL 1 DAY) AS days(day),
                range(24) AS hours(hour)
            WHERE line_id = 'central' OR day < TIMESTAMP '2026-06-05'
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.line_reliability_daily (
                service_date DATE,
                line_id TEXT,
                line_name TEXT,
                mode_name TEXT,
                total_observations INTEGER,
                operating_observations INTEGER,
                good_service_observations INTEGER,
                planned_closure_observations INTEGER,
                disrupted_observations INTEGER,
                observed_minutes INTEGER,
                estimated_disruption_minutes INTEGER,
                observed_uptime_pct DOUBLE,
                planned_closure_pct DOUBLE,
                unplanned_disruption_pct DOUBLE,
                full_day_coverage_pct DOUBLE,
                coverage_quality TEXT,
                disruption_event_count INTEGER,
                resolved_disruption_event_count INTEGER,
                mean_recovery_minutes DOUBLE
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.line_reliability_daily VALUES
                (DATE '2026-07-06', 'central', 'Central', 'tube', 200, 180, 135, 9, 36,
                 1000, 180, 75.0, 5.0, 20.0, 69.44, 'insufficient', 2, 1, 35.0),
                (DATE '2026-07-05', 'central', 'Central', 'tube', 288, 220, 209, 0, 11,
                 1440, 55, 95.0, 0.0, 5.0, 100.0, 'reliable', 1, 1, 20.0)
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.line_reliability_rolling_7d (
                window_end_date DATE,
                window_start_date DATE,
                line_id TEXT,
                line_name TEXT,
                mode_name TEXT,
                total_observations_7d INTEGER,
                operating_observations_7d INTEGER,
                good_service_observations_7d INTEGER,
                disrupted_observations_7d INTEGER,
                observed_minutes_7d INTEGER,
                estimated_disruption_minutes_7d INTEGER,
                disruption_event_count_7d INTEGER,
                resolved_disruption_event_count_7d INTEGER,
                observed_uptime_pct_7d DOUBLE,
                planned_closure_pct_7d DOUBLE,
                unplanned_disruption_pct_7d DOUBLE,
                coverage_pct_7d DOUBLE,
                coverage_quality_7d TEXT,
                least_reliable_rank_7d INTEGER
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.line_reliability_rolling_7d VALUES
                (DATE '2026-07-06', DATE '2026-06-30', 'central', 'Central',
                 'tube', 488, 400, 344, 47, 2440, 235, 3, 2, 86.0, 2.25, 11.75,
                 24.21, 'insufficient', NULL),
                (DATE '2026-07-06', DATE '2026-06-30', 'victoria', 'Victoria',
                 'tube', 1960, 1600, 1520, 80, 9800, 400, 4, 4, 95.0, 0.0, 5.0,
                 97.22, 'reliable', 1)
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.disruption_events (
                disruption_event_id TEXT,
                line_id TEXT,
                line_name TEXT,
                mode_name TEXT,
                event_started_at TIMESTAMP,
                event_ended_at TIMESTAMP,
                event_duration_minutes DOUBLE,
                observation_count INTEGER,
                observed_disruption_minutes INTEGER,
                worst_status_description TEXT,
                worst_disruption_priority INTEGER,
                latest_reason TEXT,
                end_reason TEXT,
                is_resolved BOOLEAN
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.disruption_events VALUES (
                'event-1', 'central', 'Central', 'tube',
                TIMESTAMP '2026-07-06 10:05:00',
                TIMESTAMP '2026-07-06 10:40:00', 35.0, 7, 35,
                'Minor Delays', 70, 'Synthetic signal failure.', 'recovered', TRUE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.network_status_mix_daily (
                service_date DATE,
                mode_name TEXT,
                status_description TEXT,
                status_category TEXT,
                is_disrupted BOOLEAN,
                observation_count INTEGER
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.network_status_mix_daily VALUES
                (DATE '2026-07-06', 'tube', 'Good Service', 'good', FALSE, 150),
                (DATE '2026-07-06', 'tube', 'Minor Delays', 'unplanned', TRUE, 50),
                (DATE '2026-07-05', 'tube', 'Good Service', 'good', FALSE, 275),
                (DATE '2026-07-05', 'tube', 'Minor Delays', 'unplanned', TRUE, 13)
            """
        )
        conn.execute(
            """
            CREATE TABLE analytics.network_disruption_hourly (
                service_date DATE,
                mode_name TEXT,
                weekday_index INTEGER,
                weekday_name TEXT,
                hour_of_day INTEGER,
                observation_count INTEGER,
                operating_observation_count INTEGER,
                disrupted_observation_count INTEGER,
                disruption_pct DOUBLE
            )
            """
        )
        conn.execute(
            """
            INSERT INTO analytics.network_disruption_hourly VALUES
                (DATE '2026-07-06', 'tube', 1, 'Mon', 8, 20, 20, 5, 25.0),
                (DATE '2026-07-06', 'tube', 1, 'Mon', 9, 20, 20, 2, 10.0),
                (DATE '2026-07-05', 'tube', 0, 'Sun', 8, 20, 20, 0, 0.0),
                (DATE '2026-07-05', 'tube', 0, 'Sun', 3, 12, 0, 0, NULL)
            """
        )

    monkeypatch.setenv("DUCKDB_PATH", str(db_path))
    get_settings.cache_clear()
    yield db_path
    get_settings.cache_clear()


@pytest.fixture
async def client(test_duckdb_path: Path) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
