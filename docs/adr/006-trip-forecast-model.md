# ADR 006: Forecast trip disruption with nested averages

## Status

Accepted, December 2026.

## Context

The dashboard should help someone judge a future trip. The data supports the
question "was this line disrupted at times like this?". It has no passenger
counts, so it cannot answer "will it be crowded?".

There are 50 days of Tube history with gaps, and four days for other modes.

## Decision

Estimate the chance of unplanned disruption from `line_disruption_hourly` with
four nested averages: mode, line, weekday or weekend part of the day, then
hour. Each level is pulled towards the one above it, so a thin hour stays close
to the line's usual rate. The code is `src/tfl_intel/serving/forecast.py`.

Give no number when:

- the line has under 14 days of history, or the hour under three matching days;
- the line is usually closed at that hour;
- at least half of the open samples at that hour were planned closures;
- the date is 25 December, when TfL does not normally run trains.

## Evidence

Each of 19 days (27 September to 17 November 2026) was predicted using only
earlier days. Lower Brier scores are better.

| Model | Brier score |
|---|---|
| Network average | 0.1746 |
| Line average | 0.1622 |
| This forecast | 0.1585 |

The gain over the line average is small. Its 95% interval, resampling whole
days, runs from 0.0074 better to 0.0009 worse, so it is not yet conclusive.

| Forecast | Mean forecast | Actually disrupted |
|---|---|---|
| 0-20% | 12.2% | 11.6% |
| 20-40% | 29.1% | 30.8% |
| 40-60% | 46.8% | 36.5% |
| 60-80% | 69.6% | 54.5% |
| 80-100% | 81.8% | 72.1% |

Forecasts above 40% run high, so the page says so and rounds to the nearest 5%.
Prior weights were compared on the 20 days before the test period. That
comparison counted planned closures as running time; the weights were not
retuned when this was corrected.

Reproduce with `python scripts/backtest_trip_forecast.py <duckdb file>`.

## Consequences

- No training job, model file or new dependency. The forecast updates with each
  five-minute rebuild.
- It does not know about engineering work, strikes, events or bank holidays.
- Repeat the backtest once there are three months of steady collection. Try
  weekday effects and a regression model then, and keep them only if they win.
