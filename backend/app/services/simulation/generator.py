"""Deterministic fault-free telemetry (context/system_design.md §3).

Every series draws from its own random streams, seeded from the run seed and stable CRC32 keys.
The result therefore does not depend on iteration order, on which other series exist, or on the
run length: a longer run starts with exactly the values of a shorter one.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from itertools import accumulate
from zlib import crc32

import numpy as np
from numpy.typing import NDArray

from app.core.enums import ComponentType, LinkType
from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE
from app.core.versions import SIM_VERSION_MAJOR
from app.services.simulation.profiles import Profile, profile_for
from app.services.topology.blueprints import TopologyBlueprint
from app.services.topology.graph import TopologyGraph

SeriesKey = tuple[str, str]  # (component key, metric name)
FloatArray = NDArray[np.float64]
Telemetry = dict[SeriesKey, NDArray[np.float32]]

DAY = 1440  # points per simulated day at one point per minute
PHASE_JITTER = 60  # series peak within this many minutes of the network's busy hour
DRIFT_REVERSION = 0.02
SPIKE_PROBABILITY = 0.004
# Metrics driven by another series inherit its noise, so they add only part of their own.
COUPLED_NOISE = 0.5


@dataclass(frozen=True)
class SimComponent:
    key: str
    component_type: ComponentType
    link_type: LinkType | None = None


@dataclass(frozen=True)
class SimTopology:
    """What the simulator needs to know about a topology."""

    key: str
    components: tuple[SimComponent, ...]
    graph: TopologyGraph[str]

    @classmethod
    def from_blueprint(cls, blueprint: TopologyBlueprint) -> "SimTopology":
        return cls(
            key=blueprint.key,
            components=tuple(
                SimComponent(c.key, c.component_type, c.link_type) for c in blueprint.components
            ),
            graph=TopologyGraph((c.key for c in blueprint.components), blueprint.edges),
        )

    def component(self, key: str) -> SimComponent:
        return next(c for c in self.components if c.key == key)

    def below(self, key: str, component_type: ComponentType) -> list[str]:
        """Keys of the components of one type downstream of `key`."""
        downstream = self.graph.downstream(key)
        return self._of_type(downstream, component_type)

    def above(self, key: str, component_type: ComponentType) -> list[str]:
        """Keys of the components of one type upstream of `key`."""
        return self._of_type(self.graph.upstream(key), component_type)

    def neighbour_cells(self, cell: str) -> list[str]:
        """The other cells of the same DU."""
        return [
            key
            for du in self.above(cell, ComponentType.DU)
            for key in self.below(du, ComponentType.CELL)
            if key != cell
        ]

    def _of_type(self, keys: Collection[str], component_type: ComponentType) -> list[str]:
        return [
            c.key for c in self.components if c.key in keys and c.component_type == component_type
        ]


def generate_normal(topology: SimTopology, seed: int, points: int) -> Telemetry:
    """Fault-free telemetry for every applicable metric of every component."""
    busy_hour = rng(seed, topology.key).uniform(0, DAY)
    raw: dict[SeriesKey, FloatArray] = {}
    profiles: dict[SeriesKey, Profile] = {}

    for component in topology.components:
        for metric in METRICS_BY_COMPONENT_TYPE[component.component_type]:
            profile = scaled_profile(topology, component, metric)
            key = (component.key, metric)
            profiles[key] = profile
            raw[key] = _independent_series(topology.key, key, profile, busy_hour, seed, points)

    _couple(topology, raw, profiles)
    return {key: finalize(key[1], values) for key, values in raw.items()}


def rng(seed: int, *names: str) -> np.random.Generator:
    """A random stream of its own for each combination of seed and names."""
    return np.random.Generator(np.random.PCG64(_seed_sequence(seed, *names)))


def _seed_sequence(seed: int, *names: str) -> np.random.SeedSequence:
    # crc32, not hash(): Python randomizes hash() per process.
    return np.random.SeedSequence([seed, *(crc32(n.encode()) for n in names), SIM_VERSION_MAJOR])


def scaled_profile(topology: SimTopology, component: SimComponent, metric: str) -> Profile:
    profile = profile_for(component.component_type, component.link_type, metric)
    if metric != "active_sessions":
        return profile
    cells = len(topology.below(component.key, ComponentType.CELL))
    return Profile(profile.baseline * cells, profile.sigma * cells, profile.daily_swing)


def _independent_series(
    topology_key: str,
    key: SeriesKey,
    profile: Profile,
    busy_hour: float,
    seed: int,
    points: int,
) -> FloatArray:
    component_key, metric = key
    # One stream per ingredient, so each is a prefix of itself for any run length.
    streams = _seed_sequence(seed, topology_key, component_key, metric).spawn(6)
    phase, drift, noise, spike_at, spike_size, spike_shape = (
        np.random.Generator(np.random.PCG64(stream)) for stream in streams
    )

    t = np.arange(points)
    offset = busy_hour + phase.uniform(-PHASE_JITTER, PHASE_JITTER)
    daily = 1 + profile.daily_swing * np.sin(2 * np.pi * (t + offset) / DAY)

    # The noise-based cap keeps drift negligible for metrics that barely move (availability).
    step = min(0.002 * abs(profile.baseline), 0.1 * profile.sigma)
    walk = accumulate(
        drift.normal(0, step, points), lambda level, change: (1 - DRIFT_REVERSION) * level + change
    )

    return (
        profile.baseline * daily
        + np.fromiter(walk, float, points)
        + noise.normal(0, profile.sigma, points)
        + _spikes(metric, profile.sigma, points, spike_at, spike_size, spike_shape)
    )


def _spikes(
    metric: str,
    sigma: float,
    points: int,
    at: np.random.Generator,
    size: np.random.Generator,
    shape: np.random.Generator,
) -> FloatArray:
    """Harmless 1-2 point spikes in the metric's bad direction, to tempt the detectors."""
    starts = at.random(points) < SPIKE_PROBABILITY
    heights = starts * size.uniform(2, 3, points) * sigma
    long, flipped = shape.random((points, 2)).T < 0.5

    direction = METRICS[metric].bad_direction
    if direction == "down":
        heights = -heights
    elif direction == "both":
        heights = np.where(flipped, -heights, heights)

    second = np.zeros(points)
    second[1:] = (heights * long)[:-1]
    return np.where(starts, heights, second)


def _couple(
    topology: SimTopology,
    raw: dict[SeriesKey, FloatArray],
    profiles: Mapping[SeriesKey, Profile],
) -> None:
    """Make related series agree with each other (§3.3)."""
    by_type: dict[ComponentType, list[str]] = {}
    for component in topology.components:
        by_type.setdefault(component.component_type, []).append(component.key)

    def driven_by_load(key: SeriesKey, cells: list[str]) -> None:
        profile = profiles[key]
        load = sum(raw[cell, "traffic_load_mbps"] for cell in cells)
        expected = sum(profiles[cell, "traffic_load_mbps"].baseline for cell in cells)
        own = raw[key] - profile.baseline
        raw[key] = profile.baseline * load / expected + COUPLED_NOISE * own

    for cell in by_type.get(ComponentType.CELL, []):
        driven_by_load((cell, "prb_utilization_pct"), [cell])
    for du in by_type.get(ComponentType.DU, []):
        driven_by_load((du, "cpu_utilization"), topology.below(du, ComponentType.CELL))

    # End-to-end latency = the radio part (whatever the path does not explain) + the path itself.
    for ue_group in by_type.get(ComponentType.UE_GROUP, []):
        path = [
            (key, metric)
            for key in topology.graph.upstream(ue_group)
            for metric, kind in (
                ("latency_ms", ComponentType.TRANSPORT_LINK),
                ("processing_delay_ms", ComponentType.DU),
            )
            if key in by_type.get(kind, [])
        ]
        for series in path:
            raw[ue_group, "latency_ms"] += raw[series] - profiles[series].baseline


def finalize(metric_name: str, values: FloatArray) -> NDArray[np.float32]:
    """Whole numbers for counts, and nothing outside the metric's valid range."""
    metric = METRICS[metric_name]
    if metric.unit == "count":
        values = np.rint(values)
    return np.clip(values, metric.minimum, metric.maximum).astype(np.float32)
