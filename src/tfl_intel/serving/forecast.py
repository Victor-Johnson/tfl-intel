"""Historical disruption forecast for one line, day type and hour.

The model is a nested average. A line's rate is pulled towards its mode, the
rate for a weekday/weekend part of the day is pulled towards the line, and the
rate for a single hour is pulled towards that part of the day. Little evidence
therefore gives an answer close to the line's usual rate, not an extreme one.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from datetime import date

POLLS_PER_HOUR = 12
MIN_HISTORY_DAYS = 14
MIN_HOUR_DAYS = 3
# Prior weights, in hours of observation. Chosen on the backtest's tuning days.
LINE_PRIOR_HOURS = 40.0
PATTERN_PRIOR_HOURS = 20.0
MIN_CHANCE = 0.01
MAX_CHANCE = 0.98


@dataclass(frozen=True)
class HourObservation:
    """Polls for one line in one London-time hour of one day."""

    service_date: date
    line_id: str
    hour: int
    polls: int
    operating_polls: int
    planned_polls: int
    disrupted_polls: int

    @property
    def running_polls(self) -> int:
        """Open polls without a planned closure, where a delay could show."""

        return self.operating_polls - self.planned_polls


def is_weekend(service_date: date) -> bool:
    return service_date.weekday() >= 5


def day_part(hour: int) -> int:
    """Group hours into early, morning peak, midday, evening peak and late."""

    return sum(hour >= start for start in (7, 10, 16, 20))


class DisruptionForecast:
    """Fit on observations from a single mode, then predict any line and hour."""

    def __init__(self, observations: Iterable[HourObservation]) -> None:
        # Each total is [disrupted hours, running hours].
        self._totals: dict[Hashable, list[float]] = {}
        for row in observations:
            weekend = is_weekend(row.service_date)
            for key in self._keys(row.line_id, weekend, row.hour):
                total = self._totals.setdefault(key, [0.0, 0.0])
                total[0] += row.disrupted_polls / POLLS_PER_HOUR
                total[1] += row.running_polls / POLLS_PER_HOUR

    @staticmethod
    def _keys(line_id: str, weekend: bool, hour: int) -> tuple[Hashable, ...]:
        return (
            (),
            (line_id,),
            (line_id, weekend, "part", day_part(hour)),
            (line_id, weekend, "hour", hour),
        )

    def chance(self, line_id: str, weekend: bool, hour: int) -> float | None:
        """Return the chance that a poll in this hour shows disruption."""

        disrupted, running = self._totals.get((), [0.0, 0.0])
        if not running:
            return None
        estimate = disrupted / running
        priors = (LINE_PRIOR_HOURS, PATTERN_PRIOR_HOURS, PATTERN_PRIOR_HOURS)
        keys = self._keys(line_id, weekend, hour)[1:]
        for key, prior in zip(keys, priors, strict=True):
            disrupted, running = self._totals.get(key, [0.0, 0.0])
            estimate = (disrupted + prior * estimate) / (running + prior)
        return min(MAX_CHANCE, max(MIN_CHANCE, estimate))

    def line_average(self, line_id: str) -> float | None:
        """Return the line's plain disrupted share of the time it was running."""

        disrupted, running = self._totals.get((line_id,), [0.0, 0.0])
        return disrupted / running if running else None
