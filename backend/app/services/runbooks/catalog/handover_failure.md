---
fault_type: handover_failure
version: 1
title: Handover failures
component_type: cell
symptom_tags:
  - cell:handover_failure_rate_pct:up
  - ue_group:packet_loss_pct:up
confirmation_checks:
  - id: mobility.handover_failures
    expects: Handovers fail more often than usual
    rule: {at: root, metric: handover_failure_rate_pct, change: up}
  - id: users.packet_loss
    expects: Users of the cell lose more packets
    rule: {at: users, metric: packet_loss_pct, change: up}
  - id: radio.signal_quality
    expects: The signal quality of the cell is as usual
    rule: {at: root, metric: sinr_db, change: steady}
alternatives: [radio_interference, cell_outage]
safe_next_checks:
  - id: mobility.handover_failures
    text: Inspect which neighbouring cells the failed handovers were heading for.
  - id: mobility.neighbour_cells
    text: Compare the neighbour list of the cell with the cells that are really next to it.
---
Users moving out of the cell often fail to reach the next one. The radio signal is fine, so the
problem lies in how cells hand users over to each other.
