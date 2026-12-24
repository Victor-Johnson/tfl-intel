select
    line_name,
    event_started_at,
    event_ended_at,
    worst_status_description,
    latest_reason,
    observation_count,
    observed_disruption_minutes,
    case end_reason
        when 'recovered' then 'returned to Good Service'
        when 'service_closed' then 'ended at service closure'
        when 'planned_closure' then 'became a planned closure'
        when 'collection_gap' then 'unknown: collection gap'
        else 'still open at latest sample'
    end as resolution_state
from analytics.disruption_events
where line_id = {{line_id}}
  and event_started_at >= now() - interval '90 days'
order by event_started_at desc
limit 30;
