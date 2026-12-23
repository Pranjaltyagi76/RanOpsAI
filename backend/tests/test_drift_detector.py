import numpy as np
import pytest

from app.services.detection import drift, stat
from app.services.detection.drift import DriftConfig

BASE = 50 + np.random.default_rng(1).normal(0, 1, 360)


def _detect(values: np.ndarray, metric: str = "latency_ms") -> list:
    jumps = stat.detect("X", metric, values, stat.StatConfig())
    return drift.detect("X", metric, values, DriftConfig(), jumps)


def _ramp(size: float) -> np.ndarray:
    values = BASE.copy()
    values[180:240] += np.linspace(0, size, 60)
    values[240:] += size
    return values


def test_a_slow_change_is_found_where_the_statistical_detector_sees_nothing() -> None:
    values = _ramp(10)
    assert stat.detect("X", "latency_ms", values, stat.StatConfig()) == []

    (found,) = _detect(values)

    assert 200 < found.start < 240 <= found.end
    assert found.score >= found.threshold == 6
    assert found.observed > found.baseline + 6
    assert found.explanation.startswith("Latency slowly rose to about ")


def test_only_the_bad_direction_counts() -> None:
    assert _detect(_ramp(-10)) == []
    (found,) = _detect(_ramp(-10), "throughput_mbps")
    assert "slowly fell" in found.explanation


def test_noise_and_reported_jumps_are_no_drift() -> None:
    assert _detect(BASE) == []

    jump = BASE.copy()
    jump[180:240] += 20
    assert stat.detect("X", "latency_ms", jump, stat.StatConfig())
    assert _detect(jump) == []


@pytest.mark.parametrize("points", [0, 5, 60, 90])
def test_too_little_history_gives_nothing(points: int) -> None:
    assert _detect(np.linspace(0, 100, points)) == []


def test_missing_values_are_skipped() -> None:
    values = _ramp(10)
    values[::4] = np.nan
    assert len(_detect(values)) == 1

    values[180:] = np.nan
    assert _detect(values) == []
