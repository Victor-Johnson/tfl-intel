import shutil
from datetime import date
from pathlib import Path

import duckdb
import pytest
from httpx import AsyncClient
from pytest import MonkeyPatch

from tfl_intel.serving.routers import planner


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(planner, "london_today", lambda: date(2026, 12, 1))


async def _plan(
    client: AsyncClient, line: str = "central", day: str = "2026-12-07", hour: int = 8
) -> dict[str, object]:
    response = await client.get(
        f"/api/v1/lines/{line}/forecast", params={"travel_date": day, "hour": hour}
    )
    assert response.status_code == 200
    payload: dict[str, object] = response.json()
    return payload


@pytest.mark.anyio
async def test_forecast_reflects_a_repeated_peak(client: AsyncClient) -> None:
    busy = await _plan(client, hour=8)
    calm = await _plan(client, hour=13)

    assert busy["outcome"] == calm["outcome"] == "forecast"
    assert busy["day_type"] == "weekday"
    assert busy["chance_pct"] > busy["line_average_pct"] > calm["chance_pct"]  # type: ignore[operator]
    assert len(busy["hours"]) == 24  # type: ignore[arg-type]
    recent = busy["recent"]
    assert isinstance(recent, list)
    assert len(recent) == 14
    assert recent[-1] == {
        "service_date": "2026-07-03",
        "disrupted_pct": 75.0,
        "planned_closure_pct": 0.0,
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("line", "day", "hour", "outcome"),
    [
        ("central", "2026-12-07", 3, "usually_closed"),
        ("central", "2026-12-05", 14, "often_planned_closure"),
        ("victoria", "2026-12-07", 8, "not_enough_history"),
        ("central", "2026-12-25", 8, "no_service"),
    ],
)
async def test_forecast_withholds_a_number_without_evidence(
    client: AsyncClient, line: str, day: str, hour: int, outcome: str
) -> None:
    plan = await _plan(client, line, day, hour)

    assert plan["outcome"] == outcome
    assert plan["chance_pct"] is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("line", "day", "hour", "status"),
    [
        ("unknown", "2026-12-07", 8, 404),
        ("central", "2026-11-30", 8, 422),
        ("central", "2027-06-01", 8, 422),
        ("central", "2026-12-07", 24, 422),
    ],
)
async def test_forecast_rejects_bad_input(
    client: AsyncClient, line: str, day: str, hour: int, status: int
) -> None:
    response = await client.get(
        f"/api/v1/lines/{line}/forecast", params={"travel_date": day, "hour": hour}
    )

    assert response.status_code == status


@pytest.mark.anyio
async def test_forecast_is_refitted_when_the_snapshot_is_replaced(
    client: AsyncClient, test_duckdb_path: Path
) -> None:
    before = await _plan(client, hour=13)
    replacement = test_duckdb_path.with_name("next.duckdb")
    shutil.copy(test_duckdb_path, replacement)
    with duckdb.connect(str(replacement)) as conn:
        conn.execute(
            "UPDATE analytics.line_disruption_hourly "
            "SET disrupted_observation_count = 12 WHERE hour_of_day = 13"
        )
    replacement.replace(test_duckdb_path)

    after = await _plan(client, hour=13)

    assert after["chance_pct"] > before["chance_pct"]  # type: ignore[operator]
