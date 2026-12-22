import itertools

import numpy as np
import pytest

from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE
from app.core.seeds import BENCHMARK_SEEDS, SHOWCASE_SEEDS, TRAINING_SEEDS, VISITOR_SEEDS
from app.services.simulation.generator import (
    SimComponent,
    SimTopology,
    Telemetry,
    generate_normal,
)
from app.services.simulation.profiles import profile_for
from app.services.topology.blueprints import DEMO_MEDIUM, DEMO_SMALL, TopologyBlueprint
from app.services.topology.graph import TopologyGraph


def sim_topology(blueprint: TopologyBlueprint) -> SimTopology:
    return SimTopology(
        key=blueprint.key,
        components=tuple(
            SimComponent(c.key, c.component_type, c.link_type) for c in blueprint.components
        ),
        graph=TopologyGraph((c.key for c in blueprint.components), blueprint.edges),
    )


MEDIUM = sim_topology(DEMO_MEDIUM)


@pytest.fixture(scope="module")
def telemetry() -> Telemetry:
    return generate_normal(MEDIUM, seed=10_001, points=360)


def _assert_identical(a: Telemetry, b: Telemetry) -> None:
    assert a.keys() == b.keys()
    for key, values in a.items():
        assert values.tobytes() == b[key].tobytes(), key


@pytest.mark.parametrize(("blueprint", "series"), [(DEMO_SMALL, 55), (DEMO_MEDIUM, 99)])
def test_every_component_emits_its_metrics(blueprint: TopologyBlueprint, series: int) -> None:
    result = generate_normal(sim_topology(blueprint), seed=1, points=240)

    assert len(result) == series
    assert set(result) == {
        (c.key, metric)
        for c in blueprint.components
        for metric in METRICS_BY_COMPONENT_TYPE[c.component_type]
    }
    assert all(v.shape == (240,) and v.dtype == np.float32 for v in result.values())


def test_same_seed_is_bit_identical(telemetry: Telemetry) -> None:
    _assert_identical(telemetry, generate_normal(MEDIUM, seed=10_001, points=360))


def test_different_seed_or_topology_changes_every_series(telemetry: Telemetry) -> None:
    other_seed = generate_normal(MEDIUM, seed=10_002, points=360)
    other_topology = generate_normal(sim_topology(DEMO_SMALL), seed=10_001, points=360)

    for other in (other_seed, other_topology):
        assert not any(np.array_equal(telemetry[key], values) for key, values in other.items())


def test_result_does_not_depend_on_component_order(telemetry: Telemetry) -> None:
    shuffled = SimTopology(MEDIUM.key, MEDIUM.components[::-1], MEDIUM.graph)

    result = generate_normal(shuffled, seed=10_001, points=360)

    for key, values in telemetry.items():
        np.testing.assert_allclose(result[key], values, rtol=1e-6, err_msg=str(key))


def test_longer_run_starts_with_the_shorter_one(telemetry: Telemetry) -> None:
    longer = generate_normal(MEDIUM, seed=10_001, points=720)

    _assert_identical(telemetry, {key: values[:360] for key, values in longer.items()})


def test_known_output_for_this_simulator_version(telemetry: Telemetry) -> None:
    """If this fails, the output changed for identical inputs: bump SIM_VERSION."""
    sample = {
        ("LINK-BH-01", "latency_ms"): [6.17667, 6.33877, 6.53707],
        ("DU-02", "cpu_utilization"): [52.2596, 41.4001, 37.6955],
        ("UEG-04", "latency_ms"): [18.8233, 17.4829, 17.3027],
    }
    for key, expected in sample.items():
        np.testing.assert_allclose(telemetry[key][[0, 100, 359]], expected, rtol=1e-4)


def test_values_are_valid_and_never_flat(telemetry: Telemetry) -> None:
    for (component, metric), values in telemetry.items():
        limits = METRICS[metric]
        assert np.isfinite(values).all(), (component, metric)
        assert values.min() >= limits.minimum, (component, metric)
        assert values.max() <= limits.maximum, (component, metric)
        assert len(np.unique(values)) > 20, (component, metric)


def test_levels_stay_near_the_documented_baseline(telemetry: Telemetry) -> None:
    for component in MEDIUM.components:
        for metric in METRICS_BY_COMPONENT_TYPE[component.component_type]:
            baseline = profile_for(component.component_type, component.link_type, metric).baseline
            if metric == "active_sessions":
                baseline *= 4  # cells below the only CU
            mean = float(telemetry[component.key, metric].mean())
            assert mean == pytest.approx(baseline, rel=0.3), (component.key, metric)


def test_related_series_move_together() -> None:
    runs = [generate_normal(MEDIUM, seed, 360) for seed in range(10_000, 10_005)]

    def correlation(a: tuple[str, str], b: tuple[str, str]) -> float:
        return float(np.mean([np.corrcoef(run[a], run[b])[0, 1] for run in runs]))

    load = ("CELL-03", "traffic_load_mbps")
    assert correlation(load, ("CELL-03", "prb_utilization_pct")) > 0.8
    assert correlation(load, ("DU-02", "cpu_utilization")) > 0.4
    assert correlation(("LINK-BH-01", "latency_ms"), ("UEG-04", "latency_ms")) > 0.1


def test_seed_ranges_do_not_overlap() -> None:
    ranges = sorted(
        (BENCHMARK_SEEDS, TRAINING_SEEDS, SHOWCASE_SEEDS, VISITOR_SEEDS), key=lambda r: r.start
    )

    assert all(a.stop <= b.start for a, b in itertools.pairwise(ranges))
