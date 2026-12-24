select *
from {{ ref('mart_line_reliability_daily') }}
where observed_uptime_pct not between 0 and 100
   or full_day_coverage_pct not between 0 and 100
   or good_service_observations + planned_closure_observations
      + disrupted_observations + closed_observations <> total_observations
   or operating_observations + closed_observations <> total_observations
   or abs(observed_uptime_pct + planned_closure_pct
      + unplanned_disruption_pct - 100) > 0.02
   or (observed_uptime_pct is null) <> (operating_observations = 0)
