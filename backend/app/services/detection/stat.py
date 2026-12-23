"""Rolling robust statistical detector (context/system_design.md §5.1).

Compares each point with the median of the points before it, in units of their typical spread.
Medians, unlike means, are not dragged along by the anomaly itself.
"""

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

from app.core.enums import IncidentSeverity
from app.core.metrics import METRICS, BadDirection
from app.core.versions import STAT_VERSION
from app.services.detection.types import Detection, format_value, persistent_runs, severity_of

NAME = "stat"
MAD_TO_SIGMA = 1.4826  # makes the MAD of normally distributed noise equal its standard deviation
CRITICAL_AVAILABILITY = 50.0

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class StatConfig:
    window: int = 60
    min_history: int = 30
    threshold: float = 4.0
    persistence: int = 3


def rolling_baseline(values: FloatArray, config: StatConfig) -> tuple[FloatArray, FloatArray]:
    """Median and robust spread of the points before each point; NaN without enough history."""
    padded = np.concatenate((np.full(config.window, np.nan), values))
    # Row t holds the `window` points before point t, never point t itself.
    history = sliding_window_view(padded, config.window)[: len(values)]
    counts = np.count_nonzero(~np.isnan(history), axis=1)

    median = _median(history, counts)
    mad = _median(np.abs(history - median[:, None]), counts)
    # The floor keeps a perfectly flat series from turning any change into an infinite score.
    scale = np.maximum(MAD_TO_SIGMA * mad, np.maximum(1e-6, 0.01 * np.abs(median)))

    enough = counts >= config.min_history
    return np.where(enough, median, np.nan), np.where(enough, scale, np.nan)


def _median(rows: FloatArray, counts: NDArray[np.int64]) -> FloatArray:
    """Median of each row's first `counts` sorted values: sorting puts missing values last."""
    ordered = np.sort(rows, axis=1)
    row = np.arange(len(rows))
    upper = np.minimum(counts // 2, rows.shape[1] - 1)
    lower = np.maximum((counts - 1) // 2, 0)
    return (ordered[row, lower] + ordered[row, upper]) / 2


def bounds(
    metric: str, values: FloatArray, config: StatConfig
) -> tuple[FloatArray | None, FloatArray | None]:
    """Lowest and highest value that is still normal at each point; None for a side not watched."""
    median, scale = rolling_baseline(values.astype(np.float64), config)
    direction = METRICS[metric].bad_direction
    low = None if direction == BadDirection.UP else median - config.threshold * scale
    high = None if direction == BadDirection.DOWN else median + config.threshold * scale
    return low, high


def detect(
    component_key: str, metric: str, values: NDArray[np.floating], config: StatConfig
) -> list[Detection]:
    series = values.astype(np.float64)
    median, scale = rolling_baseline(series, config)

    # Dropping missing points here means they neither break nor lengthen a breach.
    observed = np.flatnonzero(~np.isnan(series))
    z = ((series - median) / scale)[observed]

    direction = METRICS[metric].bad_direction
    signs = [
        sign
        for sign, ignored in ((1, BadDirection.DOWN), (-1, BadDirection.UP))
        if direction != ignored
    ]
    detections = []
    for sign in signs:
        # Without enough history z is NaN, which never compares as a breach.
        for first, stop in persistent_runs(sign * z >= config.threshold, config.persistence):
            peak = first + int(np.argmax(sign * z[first:stop]))
            detections.append(
                _detection(
                    component_key,
                    metric,
                    start=int(observed[first]),
                    end=int(observed[stop - 1]),
                    z=float(z[peak]),
                    value=float(series[observed[peak]]),
                    baseline=float(median[observed[first]]),
                    config=config,
                )
            )
    return detections


def _detection(
    component_key: str,
    metric: str,
    *,
    start: int,
    end: int,
    z: float,
    value: float,
    baseline: float,
    config: StatConfig,
) -> Detection:
    info = METRICS[metric]
    severity = severity_of(z)
    if metric == "availability" and value < CRITICAL_AVAILABILITY:
        severity = IncidentSeverity.CRITICAL
    return Detection(
        component_key=component_key,
        metric=metric,
        detector=NAME,
        detector_version=STAT_VERSION,
        start=start,
        end=end,
        score=abs(z),
        threshold=config.threshold,
        severity=severity,
        observed=value,
        baseline=baseline,
        explanation=(
            f"{info.label} {'rose' if z > 0 else 'fell'} to {format_value(value, info.unit)} "
            f"from a recent level of {format_value(baseline, info.unit)}: "
            f"{abs(z):.1f} times its usual variation (alert at {config.threshold:g})."
        ),
    )
