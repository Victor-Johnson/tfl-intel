"""Score the trip forecast on days it has not seen.

Each day is predicted using only earlier days. Lower Brier scores are better.
Usage: python scripts/backtest_trip_forecast.py path/to/tfl_intel.duckdb
"""

import random
import sys
from collections import defaultdict
from collections.abc import Callable
from datetime import date

import duckdb

from tfl_intel.serving.forecast import (
    DisruptionForecast,
    HourObservation,
    is_weekend,
)

WARM_UP_DAYS = 10
TUNING_DAYS = 20
Predict = Callable[[HourObservation], float]


def load(path: str) -> dict[date, list[HourObservation]]:
    days: dict[date, list[HourObservation]] = defaultdict(list)
    with duckdb.connect(path, read_only=True) as conn:
        rows = conn.execute(
            """
            SELECT service_date, line_id, hour_of_day, observation_count,
                operating_observation_count, planned_closure_observation_count,
                disrupted_observation_count
            FROM analytics.line_disruption_hourly
            WHERE mode_name = 'tube'
              AND operating_observation_count > planned_closure_observation_count
              AND service_date < (
                  SELECT MAX(service_date) FROM analytics.line_disruption_hourly
              )
            ORDER BY ALL
            """
        ).fetchall()
    for row in rows:
        days[row[0]].append(HourObservation(*row))
    return dict(days)


def predictors(history: list[HourObservation]) -> dict[str, Predict]:
    model = DisruptionForecast(history)
    network = sum(r.disrupted_polls for r in history) / sum(
        r.running_polls for r in history
    )

    def line_only(row: HourObservation) -> float:
        average = model.line_average(row.line_id)
        return network if average is None else average

    def full(row: HourObservation) -> float:
        chance = model.chance(row.line_id, is_weekend(row.service_date), row.hour)
        return network if chance is None else chance

    return {
        "network average": lambda row: network,
        "line average": line_only,
        "forecast": full,
    }


def main(path: str) -> None:
    by_day = load(path)
    days = sorted(by_day)
    test_days = days[WARM_UP_DAYS + TUNING_DAYS :]
    if not test_days:
        raise SystemExit("Not enough days to test")
    errors: dict[str, list[tuple[float, int]]] = defaultdict(list)
    calibration: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for day in test_days:
        history = [row for d in days if d < day for row in by_day[d]]
        for name, predict in predictors(history).items():
            error, polls = 0.0, 0
            for row in by_day[day]:
                chance = predict(row)
                clear = row.running_polls - row.disrupted_polls
                error += row.disrupted_polls * (1 - chance) ** 2 + clear * chance**2
                polls += row.running_polls
                if name == "forecast":
                    bucket = calibration[min(4, int(chance * 5))]
                    bucket[0] += chance * row.running_polls
                    bucket[1] += row.disrupted_polls
                    bucket[2] += row.running_polls
            errors[name].append((error, polls))

    def brier(scores: list[tuple[float, int]]) -> float:
        return sum(e for e, _ in scores) / sum(n for _, n in scores)

    print(f"{len(test_days)} test days: {test_days[0]} to {test_days[-1]}")
    rng = random.Random(1)
    for name, scores in errors.items():
        gaps = []
        for _ in range(1000):
            # Resample whole days, because hours within a day move together.
            picks = rng.choices(range(len(scores)), k=len(scores))
            gaps.append(
                brier([scores[i] for i in picks])
                - brier([errors["line average"][i] for i in picks])
            )
        gaps.sort()
        print(
            f"{name:16s} Brier {brier(scores):.4f}  "
            f"vs line average, 95% interval [{gaps[25]:+.4f}, {gaps[974]:+.4f}]"
        )
    print("Forecast range: mean forecast, share actually disrupted, polls")
    for index, (forecast, seen, polls) in sorted(calibration.items()):
        print(
            f"{index * 20:3d}-{index * 20 + 20}%  {100 * forecast / polls:5.1f}%  "
            f"{100 * seen / polls:5.1f}%  {int(polls):6d}"
        )


if __name__ == "__main__":
    main(sys.argv[1])
