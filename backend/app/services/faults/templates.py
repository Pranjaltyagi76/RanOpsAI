"""Hidden part of the scenario catalogue: what each fault does to the telemetry.

Injection sizes are the defaults of context/system_design.md §4.2.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.enums import ComponentType, FaultSeverity
from app.core.metrics import METRICS

NO_FAULT = "no_fault"
KPI_DRIFT = "kpi_drift"
ATTENUATION = 0.7
RAMP_POINTS = 3
# How far one metric drifts by the end of the window, in standard deviations of its noise. A low
# drift is no larger than a harmless load swell.
DRIFT_SIGMAS = {FaultSeverity.LOW: 4, FaultSeverity.MEDIUM: 8, FaultSeverity.HIGH: 12}

Direction = Literal["up", "down", "missing"]
# ramp: full size after RAMP_POINTS. step: at once. window: grows until the window ends.
Onset = Literal["ramp", "step", "window"]


@dataclass(frozen=True)
class Effect:
    """How one metric changes, on the target or on other components around it."""

    metric: str
    # add: value + amount. scale: value x amount. level: the window's mean becomes the amount.
    # missing: nothing is reported.
    change: Literal["add", "scale", "level", "missing"]
    low: float = 0
    medium: float = 0
    high: float = 0
    # Where it shows; the target itself if none of these is set.
    below: ComponentType | None = None
    above: ComponentType | None = None
    neighbours: bool = False  # the other cells of the same DU
    hops: int = 0  # times the amount is attenuated on its way down

    def amount(self, severity: FaultSeverity) -> float:
        amounts = {
            FaultSeverity.LOW: self.low,
            FaultSeverity.MEDIUM: self.medium,
            FaultSeverity.HIGH: self.high,
        }
        return amounts[severity] * ATTENUATION**self.hops

    @property
    def place(self) -> str:
        return self.below or self.above or ("neighbours" if self.neighbours else "target")

    @property
    def direction(self) -> Direction:
        if self.change == "missing":
            return "missing"
        if self.change == "level":
            return "down" if METRICS[self.metric].bad_direction == "down" else "up"
        return "up" if self.high > (1 if self.change == "scale" else 0) else "down"


@dataclass(frozen=True)
class FaultTemplate:
    root_cause: str
    effects: tuple[Effect, ...] = ()
    # Effects that only some severities have, on top of the others.
    special: dict[FaultSeverity, tuple[Effect, ...]] = field(default_factory=dict)
    # Ids from the runbook check vocabulary (§6.5).
    expected_checks: tuple[str, ...] = ()
    onset: Onset = "ramp"

    def effects_at(self, severity: FaultSeverity) -> tuple[Effect, ...]:
        """The effects on the target come first."""
        return self.special.get(severity, ()) + self.effects

    def injection_template(self) -> dict[str, Any]:
        """JSON form, stored in `evaluation.scenario_hidden`."""
        return {
            "onset": self.onset,
            "ramp_points": RAMP_POINTS if self.onset == "ramp" else None,
            "effects": {
                severity.value: [
                    {
                        "component": effect.place,
                        "metric": effect.metric,
                        "change": effect.change,
                        "amount": round(effect.amount(severity), 4),
                    }
                    for effect in self.effects_at(severity)
                ]
                for severity in FaultSeverity
            },
        }

    def expected_symptoms(self) -> list[dict[str, str]]:
        """Of all severities together."""
        symptoms = {
            (effect.place, effect.metric, effect.direction): None
            for severity in FaultSeverity
            for effect in self.effects_at(severity)
        }
        return [{"component": c, "metric": m, "direction": d} for c, m, d in symptoms]


_CELL = ComponentType.CELL
_UE = ComponentType.UE_GROUP

_RU_DEGRADED = (
    Effect("availability", "level", 90, 50),
    Effect("availability", "level", 90, 50, below=_CELL),
)

TEMPLATES: dict[str, FaultTemplate] = {
    "backhaul_degradation": FaultTemplate(
        root_cause="transport_link_degradation",
        effects=(
            Effect("latency_ms", "add", 30, 80, 200),
            Effect("packet_loss_pct", "add", 0.5, 2, 5),
            Effect("latency_ms", "add", 30, 80, 200, below=_UE, hops=1),
            Effect("packet_loss_pct", "add", 0.5, 2, 5, below=_UE, hops=1),
            Effect("throughput_mbps", "scale", 0.95, 0.85, 0.70, below=_UE),
        ),
        expected_checks=("transport.packet_loss", "transport.adjacent_latency"),
    ),
    "cell_congestion": FaultTemplate(
        root_cause="cell_congestion",
        effects=(
            Effect("traffic_load_mbps", "scale", 1.3, 1.6, 2.0),
            Effect("prb_utilization_pct", "level", 85, 92, 98),
            Effect("throughput_mbps", "scale", 0.90, 0.75, 0.55, below=_UE),
            Effect("latency_ms", "add", 5, 15, 40, below=_UE),
        ),
        expected_checks=("cell.prb_utilization", "cell.traffic_load"),
    ),
    "ru_failure": FaultTemplate(
        root_cause="radio_unit_failure",
        special={
            FaultSeverity.LOW: _RU_DEGRADED,
            FaultSeverity.MEDIUM: _RU_DEGRADED,
            # Dead equipment sends no telemetry at all.
            FaultSeverity.HIGH: (
                *(
                    Effect(metric, "missing")
                    for metric in ("availability", "tx_power_dbm", "temperature_c")
                ),
                Effect("availability", "scale", 0, 0, 0, below=_CELL),
            ),
        },
        effects=(
            Effect("throughput_mbps", "scale", 0.9, 0.5, 0, below=_CELL),
            Effect("traffic_load_mbps", "scale", 0.9, 0.5, 0, below=_CELL),
            Effect("prb_utilization_pct", "scale", 0.9, 0.5, 0, below=_CELL),
            Effect("throughput_mbps", "scale", 0.9, 0.5, 0, below=_UE),
        ),
        expected_checks=("radio.unit_availability", "radio.transmit_power"),
        onset="step",
    ),
    "handover_failure_spike": FaultTemplate(
        root_cause="handover_failure",
        effects=(
            Effect("handover_failure_rate_pct", "add", 3, 8, 15),
            Effect("packet_loss_pct", "add", 0.1, 0.2, 0.4, below=_UE),
        ),
        expected_checks=("mobility.handover_failures", "mobility.neighbour_cells"),
    ),
    "radio_interference": FaultTemplate(
        root_cause="radio_interference",
        effects=(
            Effect("sinr_db", "add", -4, -8, -14),
            Effect("throughput_mbps", "scale", 0.90, 0.75, 0.55),
            Effect("throughput_mbps", "scale", 0.90, 0.75, 0.55, below=_UE),
        ),
        expected_checks=("radio.signal_quality", "radio.neighbour_signal"),
    ),
    "traffic_surge": FaultTemplate(
        root_cause="traffic_surge",
        effects=(
            Effect("active_ues", "scale", 1.3, 1.7, 2.2),
            Effect("traffic_load_mbps", "scale", 1.3, 1.7, 2.2, above=_CELL),
            Effect("prb_utilization_pct", "scale", 1.3, 1.7, 2.2, above=_CELL),
            # Every DU of the seeded networks serves two cells, and only one of them is busier.
            Effect("cpu_utilization", "scale", 1.15, 1.35, 1.6, above=ComponentType.DU),
        ),
        expected_checks=("users.active_users", "cell.traffic_load"),
    ),
    "du_saturation": FaultTemplate(
        root_cause="du_saturation",
        effects=(
            Effect("cpu_utilization", "level", 85, 93, 99),
            Effect("processing_delay_ms", "scale", 2, 4, 8),
            Effect("throughput_mbps", "scale", 0.95, 0.85, 0.65, below=_CELL),
            Effect("latency_ms", "add", 5, 12, 30, below=_UE),
            Effect("throughput_mbps", "scale", 0.95, 0.85, 0.65, below=_UE),
        ),
        expected_checks=("du.cpu_utilization", "du.processing_delay"),
    ),
    # Off air is off air: the scenario offers a single severity.
    "cell_outage": FaultTemplate(
        root_cause="cell_outage",
        effects=(
            Effect("availability", "scale", 0, 0, 0),
            Effect("traffic_load_mbps", "scale", 0, 0, 0),
            Effect("throughput_mbps", "scale", 0, 0, 0),
            Effect("prb_utilization_pct", "scale", 0, 0, 0),
            Effect("active_ues", "scale", 0, 0, 0, below=_UE),
            Effect("throughput_mbps", "scale", 0, 0, 0, below=_UE),
            Effect("traffic_load_mbps", "scale", 1.2, 1.2, 1.2, neighbours=True),
        ),
        expected_checks=("cell.availability", "radio.unit_availability"),
        onset="step",
    ),
    # Which metric drifts is drawn from the run seed by the injector.
    KPI_DRIFT: FaultTemplate(
        root_cause="kpi_drift",
        expected_checks=("trend.long_term", "trend.recent_changes"),
        onset="window",
    ),
    # The control case. Its harmless variation is drawn from the run seed by the injector.
    "normal_variation": FaultTemplate(root_cause=NO_FAULT),
}
