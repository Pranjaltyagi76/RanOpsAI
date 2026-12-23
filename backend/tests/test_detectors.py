import numpy as np
import pytest

from app.core.enums import ComponentType, IncidentSeverity
from app.core.metrics import METRICS_BY_COMPONENT_TYPE
from app.core.seeds import TRAINING_SEEDS
from app.services.detection import gap, iforest, stat
from app.services.detection.engine import DetectorConfig, detect
from app.services.detection.gap import GapConfig
from app.services.detection.iforest import IForestConfig
from app.services.detection.stat import StatConfig
from app.services.detection.types import MULTIVARIATE, persistent_runs
from app.services.simulation.generator import Telemetry, generate_normal
from tests.test_generator import MEDIUM

NAN = np.nan
COMPONENTS = {c.key: c.component_type for c in MEDIUM.components}


def _noise(points: int = 200, level: float = 10, sigma: float = 0.5) -> np.ndarray:
    return level + np.random.default_rng(1).normal(0, sigma, points)


def _stat(values: np.ndarray, metric: str = "latency_ms", **config):
    return stat.detect("X", metric, values, StatConfig(**config))


def test_persistent_runs() -> None:
    flags = np.array([1, 0, 1, 1, 0, 1, 1, 1], dtype=bool)

    assert persistent_runs(flags, 1) == [(0, 1), (2, 4), (5, 8)]
    assert persistent_runs(flags, 3) == [(5, 8)]
    assert persistent_runs(np.zeros(0, dtype=bool), 1) == []


@pytest.mark.parametrize("missing", [0.0, 0.3])
def test_rolling_baseline_matches_the_definition(missing: float) -> None:
    config = StatConfig()
    random = np.random.default_rng(3)
    values = random.normal(50, 5, 150)
    values[random.random(150) < missing] = NAN

    median, scale = stat.rolling_baseline(values, config)

    for t in range(150):
        history = values[max(0, t - config.window) : t]
        history = history[~np.isnan(history)]
        if len(history) < config.min_history:
            assert np.isnan(median[t]) and np.isnan(scale[t])
            continue
        expected = np.median(history)
        mad = np.median(np.abs(history - expected))
        assert median[t] == pytest.approx(expected)
        assert scale[t] == pytest.approx(max(1.4826 * mad, 0.01 * abs(expected)))


def test_a_level_shift_gives_one_detection_with_its_evidence() -> None:
    values = _noise()
    values[100:120] += 20

    (found,) = _stat(values)

    assert (found.start, found.end) == (100, 119)
    assert found.baseline == pytest.approx(np.median(values[40:100]))
    assert found.observed in values[100:120]
    assert found.score > 10
    assert found.severity == IncidentSeverity.HIGH
    assert found.explanation.startswith("Latency rose to ")


@pytest.mark.parametrize(("length", "detections"), [(1, 0), (2, 0), (3, 1)])
def test_persistence_suppresses_short_spikes(length: int, detections: int) -> None:
    values = _noise()
    values[100 : 100 + length] += 20

    assert len(_stat(values)) == detections


def test_missing_points_neither_break_nor_lengthen_a_breach() -> None:
    values = _noise()
    values[100:104] += 20
    values[101] = NAN
    (found,) = _stat(values)
    assert (found.start, found.end) == (100, 103)

    values = _noise()
    values[100:104] += 20
    values[101:103] = NAN  # only two real breaches are left
    assert _stat(values) == []


def test_only_missing_points_or_too_little_history_gives_no_decision() -> None:
    assert _stat(np.full(200, NAN)) == []
    values = _noise()
    values[20:28] += 20
    assert _stat(values) == []


def test_zero_variance_is_handled() -> None:
    flat = np.full(200, 10.0)
    assert _stat(flat) == []
    assert _stat(np.zeros(200)) == []

    flat[100:110] = 10.2  # two percent: within the floor of the scale
    assert _stat(flat) == []
    flat[100:110] = 15
    (found,) = _stat(flat)
    assert found.score == pytest.approx(50)


@pytest.mark.parametrize(
    ("metric", "shift", "detections"),
    [
        ("latency_ms", 20, 1),
        ("latency_ms", -8, 0),
        ("throughput_mbps", -8, 1),
        ("throughput_mbps", 20, 0),
        ("traffic_load_mbps", 20, 1),
        ("traffic_load_mbps", -8, 1),
    ],
)
def test_only_the_bad_direction_alerts(metric: str, shift: float, detections: int) -> None:
    values = _noise()
    values[100:110] += shift

    assert len(_stat(values, metric)) == detections


def test_availability_below_half_is_critical() -> None:
    values = _noise(level=99.9, sigma=0.03)
    values[100:110] = 20

    (found,) = _stat(values, "availability")

    assert found.severity == IncidentSeverity.CRITICAL


def test_threshold_and_persistence_are_configurable() -> None:
    values = _noise()
    values[100:105] += 4

    assert _stat(values)
    assert not _stat(values, threshold=20)
    assert not _stat(values, persistence=6)


def test_bounds_are_exactly_where_a_breach_begins() -> None:
    values = _noise()
    config = StatConfig(persistence=1)
    low, high = stat.bounds("latency_ms", values, config)
    assert low is None and np.isnan(high[: config.min_history]).all()

    for factor, detections in ((0.999, 0), (1.001, 1)):
        changed = values[:101].copy()
        changed[100] = high[100] * factor
        found = [d for d in _stat(changed, persistence=1) if d.end == 100]
        assert len(found) == detections

    low, high = stat.bounds("traffic_load_mbps", values, config)
    assert (low[60:] < high[60:]).all()


def test_gap_detector_flags_three_or_more_missing_points() -> None:
    values = _noise(50)
    values[[5, 6, 10, 11, 12, 46, 47, 48, 49]] = NAN

    found = gap.detect("X", "latency_ms", values, GapConfig())

    assert [(d.start, d.end, d.score) for d in found] == [(10, 12, 3), (46, 49, 4)]
    assert {d.severity for d in found} == {IncidentSeverity.HIGH}


@pytest.fixture(scope="module")
def normal() -> Telemetry:
    return generate_normal(MEDIUM, seed=10_001, points=360)


def _faulty(normal: Telemetry) -> Telemetry:
    faulty = {key: values.copy() for key, values in normal.items()}
    faulty["LINK-BH-01", "latency_ms"][200:230] += 60
    faulty["LINK-BH-01", "packet_loss_pct"][200:230] += 2
    return faulty


def _iforest(telemetry: Telemetry):
    return iforest.detect(telemetry, COMPONENTS, IForestConfig())


def test_iforest_finds_an_unusual_combination(normal: Telemetry) -> None:
    found = [d for d in _iforest(_faulty(normal)) if d.component_key == "LINK-BH-01"]

    assert found
    assert min(d.start for d in found) <= 202 and max(d.end for d in found) >= 227
    assert found[0].metric == MULTIVARIATE
    assert found[0].score > found[0].threshold
    assert {found[0].features[0].metric, found[0].features[1].metric} == {
        "latency_ms",
        "packet_loss_pct",
    }


def test_iforest_is_deterministic_after_retraining(normal: Telemetry) -> None:
    faulty = _faulty(normal)
    first, data_hash = _iforest(faulty), iforest.trained_models(IForestConfig()).training_data_hash

    iforest.trained_models.cache_clear()

    assert _iforest(faulty) == first
    assert iforest.trained_models(IForestConfig()).training_data_hash == data_hash


def test_iforest_threshold_leaves_half_a_percent_of_training_data(normal: Telemetry) -> None:
    config = IForestConfig()
    models = iforest.trained_models(config).by_type
    assert set(models) == set(ComponentType)

    seeds = range(config.training_seeds[0], config.training_seeds[1] + 1)
    assert seeds == TRAINING_SEEDS[:20]
    rows = np.concatenate(
        [
            iforest._features(generate_normal(MEDIUM, s, 360), "CORE-01", ComponentType.CORE)[180:]
            for s in seeds
        ]
    )
    share = (models[ComponentType.CORE].score(rows) > models[ComponentType.CORE].threshold).mean()
    assert share == pytest.approx(0.005, abs=0.004)


def test_iforest_skips_points_with_a_missing_metric(normal: Telemetry) -> None:
    faulty = _faulty(normal)
    faulty["LINK-BH-01", "availability"][:] = NAN

    assert not [d for d in _iforest(faulty) if d.component_key == "LINK-BH-01"]


def test_model_id_changes_with_every_setting() -> None:
    ids = {
        IForestConfig().model_id,
        IForestConfig(trees=50).model_id,
        IForestConfig(training_seeds=(1000, 1018)).model_id,
    }
    assert len(ids) == 3
    assert IForestConfig().model_id == IForestConfig().model_id


def test_engine_combines_all_detectors_in_time_order(normal: Telemetry) -> None:
    faulty = _faulty(normal)
    for metric in METRICS_BY_COMPONENT_TYPE[ComponentType.RU]:
        faulty["RU-01", metric][250:260] = NAN

    found = detect(faulty, COMPONENTS, DetectorConfig())

    assert {d.detector for d in found} == {"stat", "iforest", "gap"}
    assert [d.start for d in found] == sorted(d.start for d in found)
    assert sum(d.detector == "gap" for d in found) == 3
