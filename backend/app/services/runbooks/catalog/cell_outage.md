---
fault_type: cell_outage
version: 1
title: Cell outage
component_type: cell
symptom_tags:
  - cell:availability:down
  - cell:traffic_load_mbps:down
  - cell:throughput_mbps:down
  - cell:prb_utilization_pct:down
  - cell:traffic_load_mbps:up
  - ue_group:active_ues:down
  - ue_group:throughput_mbps:down
reaches: [neighbour_cells]
confirmation_checks:
  - id: cell.availability
    expects: The cell is off air
    rule: {at: root, metric: availability, change: down, at_most: 10}
  - id: cell.traffic_load
    expects: The cell carries less traffic than usual
    rule: {at: root, metric: traffic_load_mbps, change: down}
  - id: users.active_users
    expects: The cell has lost its users
    rule: {at: users, metric: active_ues, change: down}
  - id: radio.unit_availability
    expects: The Radio Unit of the cell works as usual
    rule: {at: units, metric: availability, change: steady}
alternatives: [radio_unit_failure, transport_link_degradation]
safe_next_checks:
  - id: cell.availability
    text: Inspect when the cell went off air, and whether that was planned.
  - id: radio.unit_availability
    text: Inspect whether the Radio Unit of the cell still reports normally.
---
A cell has stopped serving although its Radio Unit still runs. Its users disappear from it, and
the neighbouring cells pick up part of the traffic.
