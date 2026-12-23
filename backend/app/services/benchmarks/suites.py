"""Benchmark suites (context/benchmark.md §2). A published suite never changes."""

from collections.abc import Iterator
from dataclasses import dataclass

from app.services.faults.injector import FaultConfig
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.simulation.generator import SimTopology
from app.services.topology.blueprints import DEMO_MEDIUM, DEMO_SMALL, TopologyBlueprint

POINTS = 360
FAULT_START = 180
FAULT_POINTS = 60


@dataclass(frozen=True)
class Suite:
    name: str
    scenario_ids: tuple[str, ...]
    blueprints: tuple[TopologyBlueprint, ...]
    seeds: range

    @property
    def size(self) -> int:
        return len(self.scenario_ids) * len(self.blueprints) * len(self.seeds)


@dataclass(frozen=True)
class Case:
    topology: SimTopology
    seed: int
    fault: FaultConfig
    points: int = POINTS


SLICE_V1 = Suite(
    "slice-v1",
    ("backhaul_degradation", "cell_congestion", "normal_variation"),
    (DEMO_SMALL, DEMO_MEDIUM),
    range(1, 6),
)

FULL_V1 = Suite("full-v1", tuple(SCENARIOS_BY_ID), (DEMO_MEDIUM,), range(1, 4))

# What the server offers. A suite here has at most 30 cases (context/benchmark.md §2).
SUITES = {suite.name: suite for suite in (FULL_V1, SLICE_V1)}


def cases(suite: Suite) -> Iterator[Case]:
    for scenario_id in suite.scenario_ids:
        scenario = SCENARIOS_BY_ID[scenario_id]
        severities = scenario.severity_options
        for blueprint in suite.blueprints:
            topology = SimTopology.from_blueprint(blueprint)
            targets = sorted(
                c.key
                for c in topology.components
                if scenario.accepts(c.component_type, c.link_type)
            )
            for seed in suite.seeds:
                fault = FaultConfig(
                    scenario_id=scenario_id,
                    target_key=targets[(seed - 1) % len(targets)],
                    severity=severities[seed % len(severities)],
                    start=FAULT_START,
                    end=FAULT_START + FAULT_POINTS,
                )
                yield Case(topology, seed, fault)
