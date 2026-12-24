# TfL Intel

**[Live dashboard](https://tfl-intel.victorjohnson.dev)** ·
[Metabase](https://tfl-bi.victorjohnson.dev/public/dashboard/53cd9d8c-9445-4fff-a172-f3e75b6fae43) ·
[API docs](https://tfl-intel.victorjohnson.dev/docs) ·
[Case study](PORTFOLIO.md)

![TfL Intel live dashboard](docs/portfolio/assets/dashboard-live.png)

Transport for London (TfL) can tell you how a line is running now. But if you
travel at the same time each week, you might also want to know what has
happened on that line before.
TfL Intel keeps a history of line-status checks so you can see current status
alongside patterns from the times you usually travel.

It covers the Tube, Elizabeth line, DLR, London Overground, and Tram. The
project checks status every five minutes and shows **collection coverage**
beside its historical measures. A missed check is a gap in the evidence, not
proof that service was good.

## Questions it answers

- Is my line disrupted now, and how recent is that observation?
- At the weekday and hour I usually travel, how often was disruption observed?
- Were recent disruptions brief observations or longer sampled episodes?
- Is there enough collected history to compare two lines fairly?
- What is the chance of disruption on a line at a future date and time?

The trip forecast is an estimate from past line status, not a route planner or
a measure of crowding. [ADR 006](docs/adr/006-trip-forecast-model.md) shows how
it was tested and where it is weak. Check TfL before travelling. Overnight closure is left out of the
reliability figures, and planned closures are shown separately from unplanned
disruption. A five-minute poll can miss shorter events.

## Where it stands

Live since 24 December 2026 on a single VPS, collecting every five minutes.
Merging to `main` runs the tests and then deploys. The history starts on 6 July
2026 and has real gaps, including one from 17 November until launch. The
charts show coverage so those gaps stay visible, and line rankings stay blank
until enough of the week has been collected.

## How it works

Status checks are stored in Postgres. Airflow rebuilds and tests historical
views with DuckDB and dbt, and FastAPI serves the dashboard. Validated views
can also be explored in Metabase. The API reads a published snapshot rather
than the ingestion database.

For the metric definitions, trade-offs, and evidence, see the
[case study](PORTFOLIO.md). For what went wrong along the way, see the
[incident write-up](docs/incident-2026-09-silent-failures.md). The [runbook](docs/runbook.md) covers setup and
troubleshooting, and [deployment notes](DEPLOYMENT.md) cover the VPS.

## Run locally

Install Docker with Compose and Buildx, and [uv](https://docs.astral.sh/uv/).
Complete the [first-time setup](docs/runbook.md#first-time-setup), including
private passwords, before running:

```bash
make postgres-up
make postgres-init
make ingest-reference-data
make ingest-line-status
make duckdb-refresh
make stack-up
```

Open `http://localhost:8000/dashboard`. Run `make check` for the Python and
dbt checks. The runbook explains scheduled polling with Airflow and optional
Metabase setup.

Data provided by [Transport for London](https://tfl.gov.uk/info-for/open-data-users/).
TfL Intel is an independent, unofficial project and is not endorsed by TfL.
