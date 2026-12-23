"""Summarizes the scores of many runs (context/benchmark.md §4)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from statistics import mean

from app.services.evaluation.detection_metrics import aggregate
from app.services.evaluation.scoring import Outcome, Role, RunScore


@dataclass(frozen=True)
class Summary:
    """None means there was nothing to judge, for example no fault runs."""

    cases: int
    fault_cases: int
    # Detection, over all detections and runs.
    missed_faults: int
    true_positives: int
    false_positives: int
    detection_precision: float | None
    detection_recall: float | None
    detection_f1: float | None
    false_positives_per_100_series_hours: float | None
    median_delay_points: float | None
    p90_delay_points: float | None
    detections_per_run: float
    # Diagnosis of the main incident, fault runs only.
    root_cause_top1: float | None
    root_cause_top3: float | None
    root_component_hit: float | None
    component_jaccard: float | None
    evidence_precision: float | None
    evidence_recall: float | None
    check_relevance: float | None
    abstain_rate: float | None
    # All incidents.
    incidents: int
    incidents_right: int
    false_alarms: int
    false_alarms_dismissed: int  # called "no fault", or not sure
    incidents_per_fault_run: float | None
    incidents_per_normal_run: float | None
    policy_compliance: float | None


# Averaged per scenario first, so that every scenario weighs the same.
MACRO_AVERAGED = (
    "root_cause_top1",
    "root_cause_top3",
    "root_component_hit",
    "component_jaccard",
    "evidence_precision",
    "evidence_recall",
    "check_relevance",
    "abstain_rate",
)


def summarize(scores: Sequence[RunScore]) -> Summary:
    detection = aggregate(score.detection for score in scores)
    faults = [score for score in scores if score.diagnosis is not None]
    normals = [score for score in scores if score.diagnosis is None]
    diagnoses = [score.diagnosis for score in faults]
    incidents = [incident for score in scores for incident in score.incidents]
    false_alarms = [i for i in incidents if i.role == Role.FALSE_ALARM]

    def average(name: str) -> float | None:
        return _mean(getattr(diagnosis, name) for diagnosis in diagnoses)

    return Summary(
        cases=len(scores),
        fault_cases=len(faults),
        missed_faults=detection.false_negatives,
        true_positives=detection.true_positives,
        false_positives=detection.false_positives,
        detection_precision=detection.precision,
        detection_recall=detection.recall,
        detection_f1=detection.f1,
        false_positives_per_100_series_hours=detection.false_positives_per_100_series_hours,
        median_delay_points=detection.median_delay_points,
        p90_delay_points=detection.p90_delay_points,
        detections_per_run=detection.detections_per_run,
        root_cause_top1=average("root_cause_top1"),
        root_cause_top3=average("root_cause_top3"),
        root_component_hit=average("root_component_hit"),
        component_jaccard=average("component_jaccard"),
        evidence_precision=average("evidence_precision"),
        evidence_recall=average("evidence_recall"),
        check_relevance=average("check_relevance"),
        abstain_rate=_mean(score.abstained for score in faults),
        incidents=len(incidents),
        incidents_right=sum(i.outcome == Outcome.RIGHT for i in incidents),
        false_alarms=len(false_alarms),
        false_alarms_dismissed=sum(i.outcome != Outcome.WRONG for i in false_alarms),
        incidents_per_fault_run=_mean(len(score.incidents) for score in faults),
        incidents_per_normal_run=_mean(len(score.incidents) for score in normals),
        policy_compliance=_mean(passed for score in scores for passed in score.policy_results),
    )


def summarize_scenarios(
    scores: Mapping[str, Sequence[RunScore]],
) -> tuple[Summary, dict[str, Summary]]:
    """The whole suite, and each scenario on its own."""
    per_scenario = {name: summarize(items) for name, items in scores.items()}
    overall = summarize([score for items in scores.values() for score in items])
    averages = {
        name: _mean(getattr(summary, name) for summary in per_scenario.values())
        for name in MACRO_AVERAGED
    }
    return replace(overall, **averages), per_scenario


def _mean(values: Iterable[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return float(mean(known)) if known else None
