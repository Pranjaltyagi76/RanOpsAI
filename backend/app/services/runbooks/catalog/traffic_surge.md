---
fault_type: traffic_surge
version: 1
title: Traffic surge
component_type: ue_group
symptom_tags:
  - ue_group:active_ues:up
  - cell:traffic_load_mbps:up
  - cell:prb_utilization_pct:up
  - du:cpu_utilization:up
reaches: [upstream]
confirmation_checks:
  - id: users.active_users
    expects: Many more users than usual are active
    rule: {at: root, metric: active_ues, change: up}
  - id: cell.traffic_load
    expects: Their cell carries more traffic than usual
    rule: {at: cells, metric: traffic_load_mbps, change: up}
  - id: cell.prb_utilization
    expects: Their cell uses more of its radio resources (PRBs) than usual
    rule: {at: cells, metric: prb_utilization_pct, change: up}
  - id: users.throughput
    expects: Each user still gets the usual throughput
    rule: {at: root, metric: throughput_mbps, change: steady}
alternatives: [cell_congestion, du_saturation]
safe_next_checks:
  - id: users.active_users
    text: Compare the number of active users with the same time on other days, or with local events.
  - id: cell.traffic_load
    text: Inspect how much room the cell has left if even more users arrive.
---
Many more users than usual are active at once. Load rises from their cell up to the DU, but no
equipment is faulty and every user is still served normally.
