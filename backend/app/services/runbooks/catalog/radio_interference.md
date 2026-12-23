---
fault_type: radio_interference
version: 1
title: Radio interference
component_type: cell
symptom_tags:
  - cell:sinr_db:down
  - cell:throughput_mbps:down
  - ue_group:throughput_mbps:down
confirmation_checks:
  - id: radio.signal_quality
    expects: The signal quality (SINR) of the cell is worse than usual
    rule: {at: root, metric: sinr_db, change: down}
  - id: cell.throughput
    expects: The cell delivers less throughput than usual
    rule: {at: root, metric: throughput_mbps, change: down}
  - id: cell.user_throughput
    expects: Users of the cell get less throughput than usual
    rule: {at: users, metric: throughput_mbps, change: down}
  - id: radio.signal_strength
    expects: The signal strength (RSRP) is as usual, so the signal is disturbed and not weak
    rule: {at: root, metric: rsrp_dbm, change: steady}
alternatives: [cell_congestion, radio_unit_failure]
safe_next_checks:
  - id: radio.signal_quality
    text: Inspect when the signal quality drops, and whether that follows a daily pattern.
  - id: radio.neighbour_signal
    text: Compare the signal quality of neighbouring cells to see how far the disturbance reaches.
---
Another transmitter disturbs the radio signal of the cell. The signal is as strong as ever but less
clean, so the same radio resources carry less data.
