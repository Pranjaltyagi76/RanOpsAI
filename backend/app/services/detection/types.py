"""What every detector returns (context/system_design.md §5)."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.core.enums import IncidentSeverity

# Metric name of a detection that judges all metrics of a component together.
MULTIVARIATE = "multivariate"


@dataclass(frozen=True)
class Feature:
    """One metric's share in a multivariate detection."""

    metric: str
    observed: float
    baseline: float
    deviation: float  # in standard deviations of the training data


@dataclass(frozen=True)
class Detection:
    component_key: str
    metric: str
    detector: str
    detector_version: str
    # Point indices, both inclusive.
    start: int
    end: int
    score: float
    threshold: float
    severity: IncidentSeverity
    explanation: str
    # None when there is no single value to show (gaps, multivariate).
    observed: float | None = None
    baseline: float | None = None
    features: tuple[Feature, ...] = ()


def persistent_runs(flags: NDArray[np.bool_], min_length: int) -> list[tuple[int, int]]:
    """Half-open [first, stop) ranges of at least `min_length` consecutive true values."""
    edges = np.flatnonzero(np.diff(flags.astype(np.int8), prepend=0, append=0))
    return [
        (first, stop) for first, stop in edges.reshape(-1, 2).tolist() if stop - first >= min_length
    ]


def severity_of(deviation: float) -> IncidentSeverity:
    """Severity from a deviation in (robust) standard deviations."""
    size = abs(deviation)
    if size < 6:
        return IncidentSeverity.LOW
    return IncidentSeverity.MEDIUM if size < 10 else IncidentSeverity.HIGH


def format_value(value: float, unit: str) -> str:
    text = f"{value:.4g}" if abs(value) < 1000 else f"{value:.0f}"
    return text if unit == "count" else f"{text} {unit}"
