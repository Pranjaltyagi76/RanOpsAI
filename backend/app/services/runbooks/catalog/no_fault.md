---
fault_type: no_fault
version: 1
title: No fault
confirmation_checks:
  - id: baseline.short_lived
    expects: The anomaly lasted less than 10 minutes
    rule: {incident: short_lived}
  - id: baseline.no_lasting_change
    expects: No metric of the affected components or their neighbours stayed away from its usual level
    rule: {incident: no_lasting_change}
  - id: baseline.users_unaffected
    expects: No user group had worse latency, packet loss, or throughput
    rule: {incident: users_unaffected}
safe_next_checks:
  - id: baseline.watch_recurrence
    text: Watch whether the same metric deviates again at the same place.
---
Networks are noisy. A brief spike, or load that swells and falls back, can trip a detector although
nothing is wrong and nobody is affected.
