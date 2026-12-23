---
fault_type: cell_congestion
version: 1
title: Cell congestion
component_type: cell
symptom_tags:
  - cell:traffic_load_mbps:up
  - cell:prb_utilization_pct:up
  - ue_group:throughput_mbps:down
  - ue_group:latency_ms:up
confirmation_checks:
  - id: cell.traffic_load
    expects: The cell carries more traffic than usual
    rule: {at: root, metric: traffic_load_mbps, change: up}
  - id: cell.prb_utilization
    expects: The cell uses at least 80 % of its radio resources (PRBs)
    rule: {at: root, metric: prb_utilization_pct, change: up, at_least: 80}
  - id: cell.user_throughput
    expects: Users of the cell get less throughput than usual
    rule: {at: users, metric: throughput_mbps, change: down}
  - id: cell.user_latency
    expects: Users of the cell see higher latency
    rule: {at: users, metric: latency_ms, change: up}
alternatives: [traffic_surge, radio_interference]
safe_next_checks:
  - id: cell.prb_utilization
    text: Inspect how close the cell's PRB utilization is to its limit, and for how long.
  - id: cell.traffic_load
    text: Compare the cell's traffic load with the same time on other cells to see who causes it.
---
A cell is offered more traffic than its radio resources can carry. The equipment is healthy, but
users share too few resource blocks: each gets less throughput and waits longer.
