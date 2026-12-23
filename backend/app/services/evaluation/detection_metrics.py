"""Scores detections against the truth (context/system_design.md §5.5)."""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from statistics import median
from typing import Protocol

import numpy as np

TOLERANCE_POINTS = 10


class Located(Protocol):
    """All that matching needs to know about a detection."""

    @property
    def component_key(self) -> str: ...
    @property
    def start(self) -> int: ...
    @property
    def end(self) -> int: ...


@dataclass(frozen=True)
class CaseResult:
    is_fault: bool
    true_positives: int
    false_positives: int
    delay_points: int | None  # None: a normal run, or a fault nobody noticed
    series_hours: float


@dataclass(frozen=True)
class DetectionMetrics:
    fault_runs: int
    normal_runs: int
    true_positives: int
    false_positives: int
    false_negatives: int  # fault runs without a single true positive
    # None: nothing to divide by, for example no fault runs at all.
    precision: float | None
    recall: float | None
    f1: float | None
    false_positives_per_100_series_hours: float | None  # normal runs only
    median_delay_points: float | None
    p90_delay_points: float | None
    detections_per_run: float


def is_hit(detection: Located, affected: Collection[str], fault_start: int, fault_end: int) -> bool:
    """Whether a detection belongs to the fault: the right place at about the right time."""
    return (
        detection.component_key in affected
        and detection.start <= fault_end + TOLERANCE_POINTS
        and detection.end >= fault_start
    )


def score_case(
    detections: Sequence[Located],
    *,
    affected: Collection[str],
    fault_start: int,
    fault_end: int,
    series_count: int,
    points: int,
    interval_seconds: int = 60,
) -> CaseResult:
    """A run without affected components is a normal run: there, every detection is false."""
    hits = [d for d in detections if is_hit(d, affected, fault_start, fault_end)]
    return CaseResult(
        is_fault=bool(affected),
        true_positives=len(hits),
        false_positives=len(detections) - len(hits),
        delay_points=max(0, min(d.start for d in hits) - fault_start) if hits else None,
        series_hours=series_count * points * interval_seconds / 3600,
    )


def aggregate(results: Iterable[CaseResult]) -> DetectionMetrics:
    results = list(results)
    faults = [r for r in results if r.is_fault]
    normals = [r for r in results if not r.is_fault]
    true_positives = sum(r.true_positives for r in results)
    false_positives = sum(r.false_positives for r in results)
    detected = [r.delay_points for r in faults if r.delay_points is not None]
    normal_hours = sum(r.series_hours for r in normals)

    precision = _ratio(true_positives, true_positives + false_positives)
    recall = _ratio(len(detected), len(faults))
    return DetectionMetrics(
        fault_runs=len(faults),
        normal_runs=len(normals),
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=len(faults) - len(detected),
        precision=precision,
        recall=recall,
        f1=_ratio(2 * precision * recall, precision + recall)
        if precision is not None and recall is not None
        else None,
        false_positives_per_100_series_hours=_ratio(
            100 * sum(r.false_positives for r in normals), normal_hours
        ),
        median_delay_points=median(detected) if detected else None,
        p90_delay_points=float(np.percentile(detected, 90)) if detected else None,
        detections_per_run=(true_positives + false_positives) / max(1, len(results)),
    )


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None
