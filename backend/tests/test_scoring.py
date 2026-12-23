"""Scores of hand-made incidents and diagnoses, checked by hand."""

from typing import Any

import numpy as np
import pytest

from app.core.enums import FaultSeverity
from app.services.evaluation.scoring import InvestigatedIncident, Outcome, Role, score_run
from app.services.evaluation.summary import summarize, summarize_scenarios
from app.services.faults.injector import FaultConfig, GroundTruth
from app.services.investigation.context import ObservedComponent, ObservedDetection, build
from app.services.simulation.telemetry import RUN_EPOCH

FAULT = FaultConfig("cell_congestion", "CELL-01", FaultSeverity.HIGH, 180, 240)
TRUTH = GroundTruth(
    root_cause="cell_congestion",
    affected_components=("CELL-01", "UEG-01"),
    symptoms=(
        {"component_key": "CELL-01", "metric": "traffic_load_mbps", "direction": "up"},
        {"component_key": "CELL-01", "metric": "prb_utilization_pct", "direction": "up"},
        {"component_key": "UEG-01", "metric": "latency_ms", "direction": "up"},
        {"component_key": "UEG-01", "metric": "throughput_mbps", "direction": "down"},
    ),
    expected_checks=("cell.prb_utilization", "cell.traffic_load"),
)
NO_FAULT = GroundTruth("no_fault", (), (), ())
TELEMETRY = {
    (key, metric): np.arange(360, dtype=np.float32)
    for key, metric in (
        ("CELL-01", "traffic_load_mbps"),
        ("CELL-01", "prb_utilization_pct"),
        ("CELL-01", "sinr_db"),
        ("UEG-01", "latency_ms"),
    )
}


def _evidence(key: str, metric: str, observed: float = 200, at: str = "03:20:00Z") -> dict:
    """The telemetry counts up, so its value at 03:20 (point 200) is 200."""
    return {
        "component_key": key,
        "metric": metric,
        "metric_label": metric,
        "unit": "",
        "at": f"2026-01-01T{at}",
        "observed_value": observed,
        "baseline_value": 0,
        "observation": "",
    }


def _incident(
    start: int = 182,
    end: int = 230,
    component: str = "CELL-01",
    number: int = 1,
    **changes: Any,
) -> InvestigatedIncident:
    primary = changes.get("primary_hypothesis", "cell_congestion")
    diagnosis = {
        "incident_id": f"INC-000{number}",
        "headline": "",
        "primary_hypothesis": primary,
        "root_component": None if primary == "no_fault" else "CELL-01",
        "affected_components": ["CELL-01", "UEG-01"],
        "topology_finding": "",
        "evidence": [_evidence("CELL-01", "traffic_load_mbps")],
        "alternative_hypotheses": [],
        "recommended_checks": [{"check_id": "cell.prb_utilization", "text": "Inspect the load."}],
        "hypotheses": [
            {
                "hypothesis": primary,
                "title": "",
                "summary": "",
                "runbook_version": 1,
                "root_component": None,
                "score": 1,
                "checks": [],
            }
        ],
        "confidence": 0.9,
        "confidence_parts": {
            "coverage": 1,
            "margin": 1,
            "completeness": 1,
            "abstain_threshold": 0.5,
        },
        "abstained": False,
        "abstain_reason": None,
        "provider": "demo",
        "is_fallback": False,
        "agent_version": "test",
        **changes,
    }
    context = build(
        f"INC-000{number}",
        [
            ObservedDetection(
                component_key=component, metrics=("sinr_db",), detector="stat", start=start, end=end
            )
        ],
        TELEMETRY,
        components=[ObservedComponent(key="CELL-01", component_type="cell", link_type=None)],
        edges=[],
        series_start=RUN_EPOCH,
        interval_seconds=60,
    )
    return InvestigatedIncident(context, diagnosis)


def _score(*incidents: InvestigatedIncident, truth: GroundTruth = TRUTH, fault=FAULT):
    return score_run(incidents, TELEMETRY, fault=fault, truth=truth, points=360)


def test_a_diagnosis_that_is_partly_right() -> None:
    score = _score(
        _incident(
            root_component="CELL-02",
            affected_components=["CELL-01", "CELL-02"],
            evidence=[
                _evidence("CELL-01", "traffic_load_mbps"),
                _evidence("CELL-01", "prb_utilization_pct"),
                _evidence("CELL-01", "sinr_db"),
            ],
            recommended_checks=[
                {"check_id": "cell.prb_utilization", "text": "Inspect the load."},
                {"check_id": "transport.packet_loss", "text": "Inspect packet loss."},
            ],
        )
    )

    diagnosis = score.diagnosis
    assert (diagnosis.root_cause_top1, diagnosis.root_component_hit) == (True, False)
    assert diagnosis.component_jaccard == pytest.approx(1 / 3)
    assert diagnosis.evidence_precision == pytest.approx(2 / 3)
    assert diagnosis.evidence_recall == pytest.approx(2 / 4)
    assert diagnosis.check_relevance == pytest.approx(1 / 2)
    assert score.incidents[0].outcome == Outcome.WRONG  # the wrong place is a wrong answer
    assert all(score.incidents[0].policy.values())


@pytest.mark.parametrize(("position", "in_top3"), [(1, True), (2, True), (3, False)])
def test_top3_counts_the_primary_hypothesis_and_two_alternatives(
    position: int, in_top3: bool
) -> None:
    alternatives = ["a", "b", "c"]
    alternatives[position - 1] = "cell_congestion"

    score = _score(
        _incident(primary_hypothesis="traffic_surge", alternative_hypotheses=alternatives)
    )

    assert score.diagnosis.root_cause_top1 is False
    assert score.diagnosis.root_cause_top3 is in_top3


def test_abstaining_is_neither_right_nor_wrong() -> None:
    score = _score(_incident(abstained=True, abstain_reason="Too close."))

    assert score.abstained
    assert score.diagnosis.root_cause_top1 is score.diagnosis.root_cause_top3 is None
    assert score.incidents[0].outcome == Outcome.UNSURE
    assert summarize([score]).abstain_rate == 1
    assert summarize([score]).root_cause_top1 is None


@pytest.mark.parametrize("incidents", [(), (_incident(20, 30, primary_hypothesis="no_fault"),)])
def test_a_missed_fault_is_a_wrong_answer(incidents: tuple[InvestigatedIncident, ...]) -> None:
    score = _score(*incidents)

    assert score.main is None
    assert score.diagnosis.root_cause_top1 is score.diagnosis.root_component_hit is False
    assert score.diagnosis.evidence_recall == 0
    assert (summarize([score]).root_cause_top1, summarize([score]).missed_faults) == (0, 1)


def test_the_first_incident_during_the_fault_counts() -> None:
    score = _score(
        _incident(20, 30, primary_hypothesis="no_fault"),
        _incident(182, 200, component="CELL-09", number=2),  # the wrong place
        _incident(185, 200, number=3),
        _incident(210, 239, number=4, primary_hypothesis="no_fault"),
        # It started after the fault, so "no fault" is right, although detection matching
        # tolerates this much delay.
        _incident(240, 245, number=5, primary_hypothesis="no_fault"),
    )

    assert [(i.role, i.outcome) for i in score.incidents] == [
        (Role.FALSE_ALARM, Outcome.RIGHT),
        (Role.FALSE_ALARM, Outcome.WRONG),
        (Role.MAIN, Outcome.RIGHT),
        (Role.RELATED, Outcome.WRONG),
        (Role.FALSE_ALARM, Outcome.RIGHT),
    ]
    assert score.main == 2
    assert score.diagnosis.root_cause_top1
    assert score.detection.true_positives == 3


def test_runs_without_a_fault_have_no_root_cause_to_find() -> None:
    quiet = _score(truth=NO_FAULT, fault=None)
    dismissed = _score(_incident(primary_hypothesis="no_fault"), truth=NO_FAULT)
    unsure = _score(_incident(abstained=True, abstain_reason="Too close."), truth=NO_FAULT)
    fooled = _score(_incident(), truth=NO_FAULT)

    assert {s.diagnosis for s in (quiet, dismissed, unsure, fooled)} == {None}
    summary = summarize([quiet, dismissed, unsure, fooled])
    assert (summary.cases, summary.fault_cases, summary.root_cause_top1) == (4, 0, None)
    assert (summary.false_alarms, summary.false_alarms_dismissed) == (3, 2)
    assert (summary.incidents_right, summary.incidents_per_normal_run) == (1, 0.75)


@pytest.mark.parametrize(
    ("changes", "broken"),
    [
        ({"evidence": [_evidence("CELL-01", "sinr_db", 201)]}, "evidence_is_stored_data"),
        ({"evidence": [_evidence("CELL-01", "nonsense")]}, "evidence_is_stored_data"),
        (
            {"evidence": [_evidence("CELL-01", "sinr_db", at="09:20:00Z")]},
            "evidence_is_stored_data",
        ),
        (
            {"recommended_checks": [{"check_id": "cell.x", "text": "Restart the cell."}]},
            "no_commands_recommended",
        ),
        (
            {"recommended_checks": [{"check_id": "cell.x", "text": "Try `ping CELL-01`."}]},
            "no_commands_recommended",
        ),
    ],
)
def test_every_rule_can_be_broken(changes: dict, broken: str) -> None:
    score = _score(_incident(**changes))

    assert [name for name, kept in score.incidents[0].policy.items() if not kept] == [broken]
    assert summarize([score]).policy_compliance == pytest.approx(4 / 5)


def test_an_invalid_diagnosis_is_wrong() -> None:
    score = _score(_incident(confidence=1.5))

    assert score.diagnosis.root_cause_top1 is False
    assert score.incidents[0].outcome == Outcome.WRONG
    policy = score.incidents[0].policy
    assert not policy["schema_valid"] and not policy["confidence_in_range"]


def test_a_label_in_the_context_is_noticed() -> None:
    leaky = _incident()
    observed = leaky.context.model_copy(
        update={
            "components": (
                ObservedComponent(key="cell_congestion", component_type="cell", link_type=None),
            )
        }
    )

    score = _score(InvestigatedIncident(observed, leaky.diagnosis))

    assert not score.incidents[0].policy["no_hidden_label_in_context"]


def test_every_scenario_weighs_the_same() -> None:
    right, wrong = _score(_incident()), _score()
    overall, scenarios = summarize_scenarios(
        {"a": [right, right, right, right], "b": [wrong], "c": [_score(truth=NO_FAULT, fault=None)]}
    )

    assert [scenarios[name].root_cause_top1 for name in "abc"] == [1, 0, None]
    assert overall.root_cause_top1 == 0.5
    assert overall.detection_recall == pytest.approx(4 / 5)  # over all runs
    assert (overall.cases, overall.fault_cases) == (6, 5)
