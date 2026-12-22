"""Metric catalogue (context/system_design.md §2.1) and which component type emits what.

Shared vocabulary only: units, valid ranges, and which direction is bad. Baselines belong to the
simulator, because detectors must learn them from the data.
"""

from dataclasses import dataclass
from enum import StrEnum
from math import inf

from app.core.enums import ComponentType


class BadDirection(StrEnum):
    UP = "up"
    DOWN = "down"
    BOTH = "both"


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    unit: str
    minimum: float
    maximum: float
    bad_direction: BadDirection


_UP, _DOWN, _BOTH = BadDirection.UP, BadDirection.DOWN, BadDirection.BOTH

METRICS: dict[str, Metric] = {
    metric.name: metric
    for metric in (
        Metric("availability", "Availability", "%", 0, 100, _DOWN),
        Metric("cpu_utilization", "CPU utilization", "%", 0, 100, _UP),
        Metric("memory_utilization", "Memory utilization", "%", 0, 100, _UP),
        Metric("latency_ms", "Latency", "ms", 0, inf, _UP),
        Metric("processing_delay_ms", "Processing delay", "ms", 0, inf, _UP),
        Metric("packet_loss_pct", "Packet loss", "%", 0, 100, _UP),
        Metric("bandwidth_utilization_pct", "Bandwidth utilization", "%", 0, 100, _UP),
        Metric("throughput_mbps", "Throughput", "Mbps", 0, inf, _DOWN),
        Metric("traffic_load_mbps", "Traffic load", "Mbps", 0, inf, _BOTH),
        Metric("active_ues", "Active UEs", "count", 0, inf, _BOTH),
        Metric("active_sessions", "Active sessions", "count", 0, inf, _BOTH),
        Metric("prb_utilization_pct", "PRB utilization", "%", 0, 100, _UP),
        Metric("handover_failure_rate_pct", "Handover failure rate", "%", 0, 100, _UP),
        Metric("rsrp_dbm", "RSRP", "dBm", -140, -44, _DOWN),
        Metric("sinr_db", "SINR", "dB", -20, 40, _DOWN),
        Metric("tx_power_dbm", "Transmit power", "dBm", 0, 50, _DOWN),
        Metric("temperature_c", "Temperature", "°C", -40, 100, _UP),
    )
}

METRICS_BY_COMPONENT_TYPE: dict[ComponentType, tuple[str, ...]] = {
    ComponentType.CORE: ("availability", "latency_ms", "packet_loss_pct"),
    ComponentType.TRANSPORT_LINK: (
        "availability",
        "latency_ms",
        "packet_loss_pct",
        "bandwidth_utilization_pct",
    ),
    ComponentType.CU: (
        "availability",
        "cpu_utilization",
        "memory_utilization",
        "active_sessions",
    ),
    ComponentType.DU: (
        "availability",
        "cpu_utilization",
        "memory_utilization",
        "processing_delay_ms",
    ),
    ComponentType.RU: ("availability", "tx_power_dbm", "temperature_c"),
    ComponentType.CELL: (
        "availability",
        "prb_utilization_pct",
        "rsrp_dbm",
        "sinr_db",
        "handover_failure_rate_pct",
        "throughput_mbps",
        "traffic_load_mbps",
    ),
    ComponentType.UE_GROUP: ("active_ues", "throughput_mbps", "latency_ms", "packet_loss_pct"),
}
