"""Data-gap detector (context/system_design.md §5.3): telemetry that stopped arriving."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.enums import IncidentSeverity
from app.core.metrics import METRICS
from app.core.versions import GAP_VERSION
from app.services.detection.types import Detection, persistent_runs

NAME = "gap"


@dataclass(frozen=True)
class GapConfig:
    min_points: int = 3


def detect(
    component_key: str, metric: str, values: NDArray[np.floating], config: GapConfig
) -> list[Detection]:
    return [
        Detection(
            component_key=component_key,
            metric=metric,
            detector=NAME,
            detector_version=GAP_VERSION,
            start=first,
            end=stop - 1,
            score=float(stop - first),
            threshold=float(config.min_points),
            severity=IncidentSeverity.HIGH,
            explanation=(
                f"{METRICS[metric].label} stopped reporting for {stop - first} points in a row "
                f"(alert at {config.min_points})."
            ),
        )
        for first, stop in persistent_runs(np.isnan(values), config.min_points)
    ]
