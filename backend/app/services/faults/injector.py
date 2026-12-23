"""Applies one scenario to normal telemetry (context/system_design.md §4.1).

Only the fault window of the affected series changes; everything else stays bit-identical to the
fault-free run of the same seed.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np

from app.core.enums import ComponentType, FaultSeverity
from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE, BadDirection
from app.services.faults.templates import (
    DRIFT_SIGMAS,
    KPI_DRIFT,
    NO_FAULT,
    RAMP_POINTS,
    TEMPLATES,
    Effect,
    Onset,
)
from app.services.simulation.generator import (
    FloatArray,
    SeriesKey,
    SimTopology,
    Telemetry,
    finalize,
    rng,
    scaled_profile,
)

LOAD_SWELL = 0.2
SPIKE_SIGMAS = {FaultSeverity.LOW: 2, FaultSeverity.MEDIUM: 3, FaultSeverity.HIGH: 4}
LOAD_METRICS: dict[ComponentType, tuple[str, ...]] = {
    ComponentType.TRANSPORT_LINK: ("bandwidth_utilization_pct",),
    ComponentType.CU: ("active_sessions",),
    ComponentType.CELL: ("traffic_load_mbps", "prb_utilization_pct"),
    ComponentType.UE_GROUP: ("active_ues",),
}


@dataclass(frozen=True)
class FaultConfig:
    scenario_id: str
    target_key: str
    severity: FaultSeverity
    # Point indices, half-open: [start, end).
    start: int
    end: int


@dataclass(frozen=True)
class GroundTruth:
    root_cause: str
    affected_components: tuple[str, ...]
    symptoms: tuple[dict[str, str], ...]
    expected_checks: tuple[str, ...]


@dataclass(frozen=True)
class Injection:
    telemetry: Telemetry
    parameters: dict[str, Any]
    truth: GroundTruth


def inject(normal: Telemetry, topology: SimTopology, fault: FaultConfig, seed: int) -> Injection:
    """A changed copy of `normal`, what exactly was changed, and what should be found."""
    template = TEMPLATES[fault.scenario_id]
    telemetry = dict(normal)
    if template.root_cause == NO_FAULT:
        parameters = _vary_harmlessly(telemetry, topology, fault, seed)
        return Injection(telemetry, parameters, GroundTruth(NO_FAULT, (), (), ()))

    effects = template.effects_at(fault.severity)
    if fault.scenario_id == KPI_DRIFT:
        effects = (_drift(topology, fault, seed),)

    # Dictionary as an ordered set: the target first, then what lies around it.
    affected: dict[str, None] = {}
    symptoms = []
    applied = []
    for effect in effects:
        amount = effect.amount(fault.severity)
        for key in _places(effect, topology, fault.target_key):
            window = telemetry[key, effect.metric][fault.start : fault.end].astype(np.float64)
            changed = _apply(effect, amount, window, template.onset)
            _replace(telemetry, (key, effect.metric), fault.start, changed)
            affected[key] = None
            symptoms.append(
                {"component_key": key, "metric": effect.metric, "direction": effect.direction}
            )
            applied.append(
                {
                    "component_key": key,
                    "metric": effect.metric,
                    "change": effect.change,
                    "amount": round(amount, 4),
                }
            )

    return Injection(
        telemetry,
        {"onset": template.onset, "effects": applied},
        GroundTruth(
            template.root_cause, tuple(affected), tuple(symptoms), template.expected_checks
        ),
    )


def _places(effect: Effect, topology: SimTopology, target: str) -> list[str]:
    if effect.below:
        return topology.below(target, effect.below)
    if effect.above:
        return topology.above(target, effect.above)
    return topology.neighbour_cells(target) if effect.neighbours else [target]


def _drift(topology: SimTopology, fault: FaultConfig, seed: int) -> Effect:
    """One metric of the target, moving in its bad direction."""
    random = rng(seed, topology.key, "fault")
    target = topology.component(fault.target_key)
    metric = str(random.choice(METRICS_BY_COMPONENT_TYPE[target.component_type]))
    direction = METRICS[metric].bad_direction
    down = random.random() < 0.5 if direction == BadDirection.BOTH else direction == "down"
    sigma = scaled_profile(topology, target, metric).sigma * (-1 if down else 1)
    return Effect(metric, "add", *(sigma * DRIFT_SIGMAS[severity] for severity in FaultSeverity))


def _apply(effect: Effect, amount: float, window: FloatArray, onset: Onset) -> FloatArray:
    length = {"ramp": RAMP_POINTS, "step": 1, "window": len(window)}[onset]
    share = np.minimum(1, np.arange(1, len(window) + 1) / length)
    match effect.change:
        case "add":
            return window + share * amount
        case "scale":
            return window * (1 + share * (amount - 1))
        case "level":
            return window + share * (amount - window.mean())
        case "missing":
            return np.full(len(window), np.nan)


def _vary_harmlessly(
    telemetry: Telemetry, topology: SimTopology, fault: FaultConfig, seed: int
) -> dict[str, Any]:
    """A load swell or a short spike: tempting for detectors, but nothing is wrong."""
    random = rng(seed, topology.key, "fault")
    target = topology.component(fault.target_key)
    length = fault.end - fault.start

    load_metrics = LOAD_METRICS.get(target.component_type, ())
    if load_metrics and random.random() < 0.5:
        # Rises and falls back smoothly, so there is no jump at either end.
        swell = 1 + LOAD_SWELL * np.sin(np.pi * (np.arange(length) + 0.5) / length)
        for metric in load_metrics:
            window = telemetry[target.key, metric][fault.start : fault.end]
            _replace(telemetry, (target.key, metric), fault.start, window * swell)
        return {"variation": "load_swell", "metrics": list(load_metrics), "peak": 1 + LOAD_SWELL}

    metric = str(random.choice(METRICS_BY_COMPONENT_TYPE[target.component_type]))
    points = int(random.integers(2, 5))
    start = fault.start + int(random.integers(0, length - points + 1))
    sigmas = SPIKE_SIGMAS[fault.severity]
    sign = -1 if METRICS[metric].bad_direction == "down" else 1
    height = sign * sigmas * scaled_profile(topology, target, metric).sigma
    window = telemetry[target.key, metric][start : start + points].astype(np.float64)
    _replace(telemetry, (target.key, metric), start, window + height)
    return {
        "variation": "spike",
        "metric": metric,
        "start": start,
        "points": points,
        "sigmas": sign * sigmas,
    }


def _replace(telemetry: Telemetry, key: SeriesKey, start: int, window: FloatArray) -> None:
    values = telemetry[key].copy()  # the fault-free arrays belong to the caller
    values[start : start + len(window)] = finalize(key[1], window)
    telemetry[key] = values
