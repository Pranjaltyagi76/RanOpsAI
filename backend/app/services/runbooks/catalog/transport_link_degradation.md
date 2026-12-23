---
fault_type: transport_link_degradation
version: 1
title: Transport link degradation
component_type: transport_link
symptom_tags:
  - transport_link:latency_ms:up
  - transport_link:packet_loss_pct:up
  - ue_group:latency_ms:up
  - ue_group:packet_loss_pct:up
  - ue_group:throughput_mbps:down
confirmation_checks:
  - id: transport.latency_above_baseline
    expects: Latency on the link is higher than usual
    rule: {at: root, metric: latency_ms, change: up}
  - id: transport.packet_loss
    expects: Packet loss on the link is higher than usual
    rule: {at: root, metric: packet_loss_pct, change: up}
  - id: transport.downstream_latency
    expects: Most user groups behind the link see higher latency
    rule: {at: users, metric: latency_ms, change: up}
alternatives: [upstream_congestion, du_saturation]
safe_next_checks:
  - id: transport.packet_loss
    text: Inspect packet loss on the link and see whether it rises and falls with latency.
  - id: transport.adjacent_latency
    text: Compare latency on the links before and after this one to confirm where the delay starts.
---
A backhaul, midhaul, or fronthaul link has become slow or lossy. Everything behind the link keeps
running, but all traffic passes through it, so the user groups below it see the same extra delay
and loss at the same time.
