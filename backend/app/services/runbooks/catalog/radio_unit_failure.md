---
fault_type: radio_unit_failure
version: 1
title: Radio Unit failure
component_type: ru
symptom_tags:
  - ru:availability:down
  - ru:availability:missing
  - ru:tx_power_dbm:missing
  - ru:temperature_c:missing
  - cell:availability:down
  - cell:throughput_mbps:down
  - cell:traffic_load_mbps:down
  - cell:prb_utilization_pct:down
  - ue_group:throughput_mbps:down
confirmation_checks:
  - id: radio.unit_availability
    expects: The Radio Unit is less available than usual, or stopped reporting
    rule: {at: root, metric: availability, change: down, or_silent: true}
  - id: cell.availability
    expects: Its cell is less available than usual
    rule: {at: cells, metric: availability, change: down}
  - id: cell.user_throughput
    expects: Users of the cell get less throughput than usual
    rule: {at: users, metric: throughput_mbps, change: down}
alternatives: [cell_outage, transport_link_degradation]
safe_next_checks:
  - id: radio.unit_availability
    text: Inspect since when the Radio Unit has been unavailable or silent.
  - id: radio.transmit_power
    text: Compare the last reported transmit power and temperature with other Radio Units.
---
A Radio Unit has partly or completely failed. Its cell loses service with it, while the DU and the
cells of other Radio Units keep working.
