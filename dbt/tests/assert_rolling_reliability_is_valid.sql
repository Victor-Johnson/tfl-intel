select *
from {{ ref('mart_line_reliability_rolling_7d') }}
where observed_uptime_pct_7d not between 0 and 100
   or coverage_pct_7d not between 0 and 100
   or abs(observed_uptime_pct_7d + planned_closure_pct_7d
      + unplanned_disruption_pct_7d - 100) > 0.02
   or (coverage_quality_7d = 'insufficient'
      and least_reliable_rank_7d is not null)
