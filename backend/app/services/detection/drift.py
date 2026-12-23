"""Slow-drift detector (context/system_design.md §5.4).

`stat` compares each point with the hour before it, so its baseline follows a slow change and
never alerts. This one compares the last few points with an hour that ended an hour ago.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.metrics import METRICS, BadDirection
from app.core.versions import DRIFT_VERSION
from app.services.detection import stat
from app.services.detection.types import Detection, format_value, persistent_runs, severity_of

NAME = "drift"


@dataclass(frozen=True)
class DriftConfig:
    recent: int = 10  # averaged, so that noise hardly matters
    reference: int = 60
    lag: int = 60  # points between the end of the reference and now
    min_history: int = 30
    # Harmless load swells reach four, and the time of day adds about one and a half.
    threshold: float = 6.0
    persistence: int = 3


def detect(
    component_key: str,
    metric: str,
    values: NDArray[np.floating],
    config: DriftConfig,
    jumps: Sequence[Detection],
) -> list[Detection]:
    """`jumps` are what `stat` found in the same series: a jump it reported is no drift."""
    if len(values) <= config.lag + config.min_history:
        return []
    series = values.astype(np.float64)
    median, scale = _reference(series, config)
    recent = _recent_mean(series, config.recent)
    z = (recent - median) / scale

    direction = METRICS[metric].bad_direction
    signs = [
        sign
        for sign, ignored in ((1, BadDirection.DOWN), (-1, BadDirection.UP))
        if direction != ignored
    ]
    unit = METRICS[metric].unit
    detections = []
    for sign in signs:
        for first, stop in persistent_runs(sign * z >= config.threshold, config.persistence):
            start = first - config.recent + 1  # the first alert already judges these points
            since = first - config.reference - config.lag
            if any(jump.start < stop and jump.end >= since for jump in jumps):
                continue
            peak = first + int(np.argmax(sign * z[first:stop]))
            detections.append(
                Detection(
                    component_key=component_key,
                    metric=metric,
                    detector=NAME,
                    detector_version=DRIFT_VERSION,
                    start=start,
                    end=stop - 1,
                    score=float(abs(z[peak])),
                    threshold=config.threshold,
                    severity=severity_of(float(z[peak])),
                    observed=float(recent[peak]),
                    baseline=float(median[peak]),
                    explanation=(
                        f"{METRICS[metric].label} slowly {'rose' if sign > 0 else 'fell'} to "
                        f"about {format_value(float(recent[peak]), unit)} from "
                        f"{format_value(float(median[peak]), unit)} one to two hours earlier: "
                        f"{abs(z[peak]):.1f} times its usual variation "
                        f"(alert at {config.threshold:g})."
                    ),
                )
            )
    return detections


def _reference(
    series: NDArray[np.float64], config: DriftConfig
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Median and spread of the reference hour that belongs to each point; NaN at the start."""
    baseline = stat.StatConfig(window=config.reference, min_history=config.min_history)
    unknown = np.full(config.lag, np.nan)
    median, scale = (
        np.concatenate((unknown, part))[: len(series)]
        for part in stat.rolling_baseline(series, baseline)
    )
    return median, scale


def _recent_mean(series: NDArray[np.float64], points: int) -> NDArray[np.float64]:
    """Mean of the last `points` values up to each point; NaN if more than half are missing."""
    present = ~np.isnan(series)
    kernel = np.ones(points)
    total = np.convolve(np.where(present, series, 0), kernel)[: len(series)]
    count = np.convolve(present, kernel)[: len(series)]
    return np.where(count * 2 > points, total / np.maximum(count, 1), np.nan)
