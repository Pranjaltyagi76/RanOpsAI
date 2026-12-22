"""Hidden part of the scenario catalogue: what each fault does to the telemetry.

Injection sizes are the initial defaults of context/system_design.md §4.2. A scenario without a
template cannot be simulated yet.
"""

from dataclasses import dataclass
from typing import Any, Literal

from app.core.enums import ComponentType, FaultSeverity
from app.core.metrics import METRICS

NO_FAULT = "no_fault"
ATTENUATION = 0.7
RAMP_POINTS = 3

Direction = Literal["up", "down"]


@dataclass(frozen=True)
class Effect:
    """How one metric changes, on the target or on every component of one type below it."""

    metric: str
    # add: value + amount. scale: value x amount. level: the window's mean becomes the amount.
    change: Literal["add", "scale", "level"]
    low: float
    medium: float
    high: float
    below: ComponentType | None = None  # None: the target itself
    hops: int = 0  # times the amount is attenuated on its way down

    def amount(self, severity: FaultSeverity) -> float:
        amounts = {
            FaultSeverity.LOW: self.low,
            FaultSeverity.MEDIUM: self.medium,
            FaultSeverity.HIGH: self.high,
        }
        return amounts[severity] * ATTENUATION**self.hops

    @property
    def direction(self) -> Direction:
        if self.change == "level":
            return "down" if METRICS[self.metric].bad_direction == "down" else "up"
        return "up" if self.high > (1 if self.change == "scale" else 0) else "down"


@dataclass(frozen=True)
class FaultTemplate:
    root_cause: str
    effects: tuple[Effect, ...] = ()
    # Ids from the runbook check vocabulary (§6.5).
    expected_checks: tuple[str, ...] = ()

    def injection_template(self) -> dict[str, Any]:
        """JSON form, stored in `evaluation.scenario_hidden`."""
        return {
            "ramp_points": RAMP_POINTS,
            "effects": [
                {
                    "component": effect.below or "target",
                    "metric": effect.metric,
                    "change": effect.change,
                    "amounts": {s.value: round(effect.amount(s), 4) for s in FaultSeverity},
                }
                for effect in self.effects
            ],
        }

    def expected_symptoms(self) -> list[dict[str, str]]:
        return [
            {
                "component": effect.below or "target",
                "metric": effect.metric,
                "direction": effect.direction,
            }
            for effect in self.effects
        ]


_UE = ComponentType.UE_GROUP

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
    # The control case. Its harmless variation is drawn from the run seed by the injector.
    "normal_variation": FaultTemplate(root_cause=NO_FAULT),
}
