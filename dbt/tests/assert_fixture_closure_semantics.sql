{% if env_var('TFL_DBT_CI_FIXTURE', 'false') == 'true' %}
-- Delay into overnight closure, planned closure, and simultaneous statuses.
with daily as (
    select * from {{ ref('mart_line_reliability_daily') }}
    where line_id = 'closures' and service_date = date '2026-07-15'
),
events as (
    select
        count(*) as episodes,
        count(*) filter (
            where end_reason = 'service_closed'
              and not is_resolved
              and event_duration_minutes = 10
        ) as ended_by_closure,
        count(*) filter (
            where end_reason = 'recovered'
              and is_resolved
              and worst_status_description = 'Severe Delays'
        ) as recovered
    from {{ ref('fct_disruption_events') }}
    where line_id = 'closures'
)
select 'closure shares are wrong' as failure
from daily
where total_observations <> 8
   or closed_observations <> 2
   or operating_observations <> 6
   or observed_uptime_pct <> 33.33
   or planned_closure_pct <> 16.67
   or unplanned_disruption_pct <> 50
   or full_day_coverage_pct <> 2.78
union all
select 'missing closures day' where not exists (select 1 from daily)
union all
select 'closure episodes are wrong'
from events
where episodes <> 2 or ended_by_closure <> 1 or recovered <> 1
union all
select 'fully closed hour must have no disruption rate'
where not exists (
    select 1 from {{ ref('line_disruption_hourly') }}
    where line_id = 'overnight'
      and observation_count = 1
      and operating_observation_count = 0
      and observed_disruption_pct is null
)
union all
select 'planned closures are missing from the hourly mart'
where (
    select coalesce(sum(planned_closure_observation_count), 0)
    from {{ ref('line_disruption_hourly') }}
    where line_id = 'closures' and service_date = date '2026-07-15'
) <> 1
union all
select 'fully closed day must have no uptime'
where not exists (
    select 1 from {{ ref('mart_line_reliability_daily') }}
    where line_id = 'overnight' and observed_uptime_pct is null
)
{% else %}
select 1 where false
{% endif %}
