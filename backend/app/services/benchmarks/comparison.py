"""Compares two benchmarks and flags regressions (context/benchmark.md §5)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

# Absorbs rounding: a drop of exactly five points is no regression.
EPSILON = 1e-9

Kind = Literal["share", "rate", "points"]
Rule = Callable[[float, float], bool]  # (before, after) -> is a regression


@dataclass(frozen=True)
class Metric:
    name: str  # field of the summary
    label: str
    kind: Kind = "share"
    higher_is_better: bool = True
    regressed: Rule | None = None


@dataclass(frozen=True)
class Change:
    metric: str
    label: str
    kind: Kind
    higher_is_better: bool
    before: float | None
    after: float | None
    has_rule: bool
    regression: bool


def _drops_by_more_than(points: float) -> Rule:
    return lambda before, after: before - after > points + EPSILON


METRICS = (
    Metric("root_cause_top1", "Root cause right", regressed=_drops_by_more_than(0.05)),
    Metric("root_cause_top3", "Root cause among the first three"),
    Metric("root_component_hit", "Root component right"),
    Metric("abstain_rate", "Not sure about a fault", higher_is_better=False),
    Metric("component_jaccard", "Affected components, overlap"),
    Metric("evidence_precision", "Evidence precision", regressed=_drops_by_more_than(0.05)),
    Metric("evidence_recall", "Evidence recall"),
    Metric("check_relevance", "Relevant recommendations"),
    Metric("policy_compliance", "Rules kept", regressed=lambda _before, after: after < 1 - EPSILON),
    Metric("detection_recall", "Faults detected", regressed=_drops_by_more_than(0.05)),
    Metric("detection_precision", "Detection precision"),
    Metric(
        "false_positives_per_100_series_hours",
        "False alarms per 100 series-hours",
        kind="rate",
        higher_is_better=False,
        regressed=lambda before, after: after > before * 1.2 + EPSILON,
    ),
    Metric(
        "median_delay_points",
        "Median detection delay",
        kind="points",
        higher_is_better=False,
        regressed=lambda before, after: after - before > 2 + EPSILON,
    ),
)


def compare(
    before: Mapping[str, Any], after: Mapping[str, Any], *, comparable: bool
) -> list[Change]:
    """Every metric side by side. Regressions are only judged between comparable benchmarks."""
    return [
        Change(
            metric=metric.name,
            label=metric.label,
            kind=metric.kind,
            higher_is_better=metric.higher_is_better,
            before=before[metric.name],
            after=after[metric.name],
            has_rule=metric.regressed is not None,
            regression=comparable and _regressed(metric, before[metric.name], after[metric.name]),
        )
        for metric in METRICS
    ]


def _regressed(metric: Metric, before: float | None, after: float | None) -> bool:
    if metric.regressed is None or before is None:
        return False
    # Nothing left to measure, for example because every diagnosis abstained.
    return after is None or metric.regressed(before, after)
