from datetime import date, timedelta

import pytest

from tfl_intel.serving.forecast import DisruptionForecast, HourObservation


def _observation(day: date, line: str, hour: int, disrupted: int) -> HourObservation:
    return HourObservation(day, line, hour, 12, 12, 0, disrupted)


def test_sparse_hour_stays_near_the_line_average() -> None:
    monday = date(2026, 6, 1)
    history = [
        _observation(monday + timedelta(days=7 * week), "central", hour, 0)
        for week in range(5)
        for hour in range(10, 16)
    ]
    history.append(_observation(monday, "central", 8, 12))

    chance = DisruptionForecast(history).chance("central", False, 8)

    assert chance is not None
    assert 0.03 < chance < 0.2


def test_repeated_pattern_overcomes_the_priors() -> None:
    monday = date(2026, 6, 1)
    history = [
        _observation(
            monday + timedelta(days=7 * week), "central", hour, 12 * (hour < 9)
        )
        for week in range(100)
        for hour in (8, 12)
    ]
    forecast = DisruptionForecast(history)

    morning = forecast.chance("central", False, 8)
    midday = forecast.chance("central", False, 12)

    assert morning is not None and midday is not None
    assert morning > 0.85
    assert midday < 0.15


def test_weekday_and_weekend_are_separate() -> None:
    history = [
        _observation(
            date(2026, 6, 1) + timedelta(days=i), "central", 9, 12 if i % 7 < 5 else 0
        )
        for i in range(140)
    ]
    forecast = DisruptionForecast(history)

    weekday = forecast.chance("central", False, 9)
    weekend = forecast.chance("central", True, 9)

    assert weekday is not None and weekend is not None
    assert weekday > weekend + 0.3


def test_no_history_gives_no_forecast() -> None:
    forecast = DisruptionForecast([])

    assert forecast.chance("central", False, 9) is None
    assert forecast.line_average("central") is None


def test_line_average_is_share_of_running_polls() -> None:
    day = date(2026, 6, 1)
    history = [
        HourObservation(day, "central", 3, 12, 0, 0, 0),
        HourObservation(day, "central", 14, 12, 12, 12, 0),
        HourObservation(day, "central", 9, 12, 12, 0, 6),
    ]

    assert DisruptionForecast(history).line_average("central") == pytest.approx(0.5)
