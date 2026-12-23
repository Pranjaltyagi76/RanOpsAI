---
fault_type: du_saturation
version: 1
title: DU saturation
component_type: du
symptom_tags:
  - du:cpu_utilization:up
  - du:processing_delay_ms:up
  - cell:throughput_mbps:down
  - ue_group:latency_ms:up
  - ue_group:throughput_mbps:down
confirmation_checks:
  - id: du.cpu_utilization
    expects: The DU uses at least 80 % of its processing power
    rule: {at: root, metric: cpu_utilization, change: up, at_least: 80}
  - id: du.processing_delay
    expects: The DU needs longer than usual to process traffic
    rule: {at: root, metric: processing_delay_ms, change: up}
  - id: du.downstream_latency
    expects: Most user groups behind the DU see higher latency
    rule: {at: users, metric: latency_ms, change: up}
alternatives: [transport_link_degradation, traffic_surge]
safe_next_checks:
  - id: du.cpu_utilization
    text: Inspect which work keeps the processor of the DU busy, and since when.
  - id: du.processing_delay
    text: Compare the processing delay with that of other DUs under similar load.
---
A Distributed Unit has run out of processing power. All of its cells share it, so all of their users
wait longer and get less throughput, while cells of other DUs are fine.
