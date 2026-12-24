"""Trip planning route backed by observed line history."""

from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query

from tfl_intel.serving.config import get_settings
from tfl_intel.serving.db import fetch_all, fetch_one
from tfl_intel.serving.forecast import (
    MIN_HISTORY_DAYS,
    MIN_HOUR_DAYS,
    DisruptionForecast,
    HourObservation,
    is_weekend,
)
from tfl_intel.serving.schemas import TripForecastResponse

router = APIRouter(prefix="/api/v1", tags=["planner"])
MAX_DAYS_AHEAD = 90
RECENT_DAYS = 14


def london_today() -> date:
    return datetime.now(ZoneInfo("Europe/London")).date()


def _pct(part: float | None) -> float | None:
    return None if part is None else round(100 * part, 1)


def _snapshot_version() -> tuple[str, int, int]:
    """Identify the published DuckDB file, which each pipeline run replaces."""

    path = get_settings().duckdb_path
    stat = Path(path).stat()
    return path, stat.st_ino, stat.st_mtime_ns


@lru_cache(maxsize=8)
def _fitted_model(
    mode_name: str, snapshot: tuple[str, int, int]
) -> tuple[tuple[HourObservation, ...], DisruptionForecast]:
    """Load and fit one mode, once per published snapshot."""

    observations = tuple(
        HourObservation(**row)
        for row in fetch_all(
            """
            SELECT
                service_date,
                line_id,
                hour_of_day AS hour,
                observation_count AS polls,
                operating_observation_count AS operating_polls,
                planned_closure_observation_count AS planned_polls,
                disrupted_observation_count AS disrupted_polls
            FROM analytics.line_disruption_hourly
            WHERE mode_name = ?
            """,
            (mode_name,),
        )
    )
    return observations, DisruptionForecast(observations)


@router.get("/lines/{line_id}/forecast", response_model=TripForecastResponse)
async def trip_forecast(
    line_id: str,
    travel_date: date,
    hour: int = Query(ge=0, le=23),
) -> dict[str, object]:
    """Estimate the chance of unplanned disruption from past matching days."""

    today = london_today()
    if not today <= travel_date <= today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(
            status_code=422,
            detail=f"travel_date must be within {MAX_DAYS_AHEAD} days from today",
        )
    line = fetch_one(
        "SELECT line_id, line_name, mode_name FROM analytics.dim_line "
        "WHERE line_id = ?",
        (line_id,),
    )
    if line is None:
        raise HTTPException(status_code=404, detail=f"Unknown line: {line_id}")

    observations, forecast = _fitted_model(line["mode_name"], _snapshot_version())
    line_rows = [row for row in observations if row.line_id == line_id]
    weekend = is_weekend(travel_date)
    history_days = len({row.service_date for row in line_rows})
    result: dict[str, object] = {
        "line_id": line_id,
        "line_name": line["line_name"],
        "travel_date": travel_date,
        "hour": hour,
        "day_type": "weekend" if weekend else "weekday",
        "history_days": history_days,
        "minimum_history_days": MIN_HISTORY_DAYS,
        "chance_pct": None,
        "planned_closure_pct": None,
        "line_average_pct": None,
        "hours": [],
        "recent": [],
    }
    # TfL runs no trains on Christmas Day, which no weekday pattern can show.
    if (travel_date.month, travel_date.day) == (12, 25):
        return result | {"outcome": "no_service"}
    if history_days < MIN_HISTORY_DAYS:
        return result | {"outcome": "not_enough_history"}

    hours: list[dict[str, object]] = []
    for each_hour in range(24):
        matching = [
            row
            for row in line_rows
            if row.hour == each_hour and is_weekend(row.service_date) == weekend
        ]
        polls = sum(row.polls for row in matching)
        operating = sum(row.operating_polls for row in matching)
        planned = sum(row.planned_polls for row in matching)
        planned_share = planned / operating if operating else None
        if len({row.service_date for row in matching}) < MIN_HOUR_DAYS:
            outcome, chance = "not_enough_history", None
        elif 2 * operating < polls:
            outcome, chance = "usually_closed", None
        elif 2 * planned >= operating:
            outcome, chance = "often_planned_closure", None
        else:
            outcome = "forecast"
            chance = forecast.chance(line_id, weekend, each_hour)
        hours.append(
            {
                "hour": each_hour,
                "outcome": outcome,
                "chance_pct": _pct(chance),
                "planned_closure_pct": _pct(planned_share),
            }
        )

    recent = sorted(
        (
            row
            for row in line_rows
            if row.hour == hour
            and row.operating_polls
            and is_weekend(row.service_date) == weekend
        ),
        key=lambda row: row.service_date,
    )[-RECENT_DAYS:]
    return result | {
        "outcome": hours[hour]["outcome"],
        "chance_pct": hours[hour]["chance_pct"],
        "planned_closure_pct": hours[hour]["planned_closure_pct"],
        "line_average_pct": _pct(forecast.line_average(line_id)),
        "hours": hours,
        "recent": [
            {
                "service_date": row.service_date,
                "disrupted_pct": _pct(row.disrupted_polls / row.operating_polls),
                "planned_closure_pct": _pct(row.planned_polls / row.operating_polls),
            }
            for row in recent
        ],
    }
