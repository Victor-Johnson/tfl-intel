# ADR 004: Separate closures from unplanned disruption

## Status

Accepted, December 2026. Replaces the V1 rule that any status other than Good
Service is a disruption.

## Context

`Service Closed` is the normal overnight state of most Tube lines. The V1 rule
counted it as disruption. In the history collected from 6 July to 17 November
2026 it made up 10,393 of 103,499 canonical Tube samples, and it lowered
observed Tube uptime from 70.2% to 63.2%. Planned engineering work was mixed
into the same figure.

## Decision

Give each sample one category: `good`, `planned`, `unplanned`, or `closed`.
Closed samples leave the uptime denominator but still count as collected data.
The other three are reported as shares of open samples. When TfL reports
several statuses at once, unplanned outranks planned, which outranks closed.

An episode counts as recovered only when Good Service is seen next. One that
runs into closing time ends as `service_closed`, with no recovery time.

## Consequences

- Tube history now reads 70.2% good, 7.0% planned, and 22.8% unplanned.
- Figures are not comparable with those published before this change.
- The split trusts TfL's wording. Engineering work reported as, for example,
  `Part Suspended` still counts as unplanned.
- The rule lives in one dbt macro, `status_category`, used by both the fact
  and dimension models.
