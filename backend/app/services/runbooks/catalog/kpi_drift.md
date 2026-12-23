---
fault_type: kpi_drift
version: 1
title: KPI drift
symptom_tags: [any]
confirmation_checks:
  - id: trend.single_metric
    expects: One metric of one component changed, and nothing else around it
    rule: {incident: single_metric}
  - id: trend.gradual
    expects: The change built up slowly instead of jumping
    rule: {incident: gradual}
safe_next_checks:
  - id: trend.long_term
    text: Compare the metric with its level over the past days to see when the trend started.
  - id: trend.recent_changes
    text: Look for recent changes to this component that could explain a slow trend.
---
One metric is slowly leaving its usual level. Nobody is affected yet, and no other metric explains
it, so it is an early sign of something wearing out or filling up rather than a failure.
