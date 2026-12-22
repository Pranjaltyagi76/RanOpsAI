"""Baseline behaviour of every metric (context/system_design.md §2.2, initial defaults)."""

from dataclasses import dataclass

from app.core.enums import ComponentType, LinkType


@dataclass(frozen=True)
class Profile:
    baseline: float
    sigma: float  # noise standard deviation, in the metric's own unit
    daily_swing: float = 0.0  # diurnal amplitude as a fraction of the baseline


def _relative(baseline: float, sigma: float, daily_swing: float = 0.05) -> Profile:
    return Profile(baseline, sigma * baseline, daily_swing)


_C = ComponentType

_PROFILES: dict[tuple[ComponentType, str], Profile] = {
    (_C.CORE, "availability"): Profile(99.95, 0.02),
    (_C.CORE, "latency_ms"): _relative(4, 0.08),
    (_C.CORE, "packet_loss_pct"): Profile(0.02, 0.01),
    (_C.TRANSPORT_LINK, "availability"): Profile(99.9, 0.03),
    (_C.TRANSPORT_LINK, "packet_loss_pct"): Profile(0.05, 0.02),
    (_C.TRANSPORT_LINK, "bandwidth_utilization_pct"): _relative(40, 0.06, 0.20),
    (_C.CU, "availability"): Profile(99.95, 0.02),
    (_C.CU, "cpu_utilization"): _relative(35, 0.06, 0.15),
    (_C.CU, "memory_utilization"): _relative(50, 0.03),
    # Per cell below the CU.
    (_C.CU, "active_sessions"): _relative(400, 0.05, 0.20),
    (_C.DU, "availability"): Profile(99.95, 0.02),
    (_C.DU, "cpu_utilization"): _relative(40, 0.06),
    (_C.DU, "memory_utilization"): _relative(55, 0.03),
    (_C.DU, "processing_delay_ms"): _relative(0.8, 0.08),
    (_C.RU, "availability"): Profile(99.9, 0.03),
    (_C.RU, "tx_power_dbm"): Profile(40, 0.3),
    (_C.RU, "temperature_c"): Profile(45, 1.0, 0.05),
    (_C.CELL, "availability"): Profile(99.9, 0.03),
    (_C.CELL, "prb_utilization_pct"): _relative(45, 0.08),
    (_C.CELL, "rsrp_dbm"): Profile(-88, 1.5),
    (_C.CELL, "sinr_db"): Profile(15, 1.2),
    (_C.CELL, "handover_failure_rate_pct"): Profile(1.0, 0.25, 0.05),
    (_C.CELL, "throughput_mbps"): _relative(250, 0.08, 0.10),
    (_C.CELL, "traffic_load_mbps"): _relative(180, 0.08, 0.20),
    (_C.UE_GROUP, "active_ues"): _relative(120, 0.05, 0.20),
    (_C.UE_GROUP, "throughput_mbps"): _relative(25, 0.08, 0.10),
    (_C.UE_GROUP, "latency_ms"): _relative(18, 0.08),
    (_C.UE_GROUP, "packet_loss_pct"): Profile(0.1, 0.03),
}

_LINK_LATENCY: dict[LinkType, Profile] = {
    LinkType.BACKHAUL: _relative(6, 0.08),
    LinkType.MIDHAUL: _relative(2, 0.08),
    LinkType.FRONTHAUL: _relative(0.2, 0.08),
}


def profile_for(component_type: ComponentType, link_type: LinkType | None, metric: str) -> Profile:
    if metric == "latency_ms" and link_type is not None:
        return _LINK_LATENCY[link_type]
    return _PROFILES[component_type, metric]
