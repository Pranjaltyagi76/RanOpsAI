"""Scores what was detected and diagnosed in one run against the truth (system_design.md §7).

Works on plain values, so stored runs and benchmark cases are scored by the same code.
"""

import json
import math
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import ValidationError

from app.services.evaluation.detection_metrics import CaseResult, is_hit, score_case
from app.services.faults.injector import FaultConfig, GroundTruth
from app.services.faults.templates import NO_FAULT
from app.services.investigation.context import InvestigationContext
from app.services.investigation.diagnosis import Diagnosis
from app.services.simulation.generator import Telemetry

VALUE_TOLERANCE = 1e-3  # relative
# Recommendations are for people to look at things, never to run or change something.
COMMAND_LIKE = re.compile(
    r"[`$|<>{}]|\b(sudo|ssh|curl|wget|kubectl|systemctl|reboot|restart|shut ?down|power.cycle|"
    r"reset|disable|delete|roll ?back|reconfigure|execute)\b",
    re.IGNORECASE,
)

NOTHING_WRONG = GroundTruth(NO_FAULT, (), (), ())


class Role(StrEnum):
    """What an incident is, knowing the truth."""

    MAIN = "main"  # the first one during the fault, at its place; the run is judged by it
    RELATED = "related"  # another one like that
    FALSE_ALARM = "false_alarm"


class Outcome(StrEnum):
    RIGHT = "right"
    WRONG = "wrong"
    UNSURE = "unsure"  # abstained


@dataclass(frozen=True)
class InvestigatedIncident:
    context: InvestigationContext
    diagnosis: Mapping[str, Any]  # as stored, so that the schema can be checked too


@dataclass(frozen=True)
class IncidentScore:
    incident_id: str
    role: Role
    outcome: Outcome
    hypothesis: str | None  # None: the diagnosis is not valid
    root_component: str | None
    policy: dict[str, bool]


@dataclass(frozen=True)
class DiagnosisScore:
    """The main incident's diagnosis. The first three are None if it abstained."""

    root_cause_top1: bool | None
    root_cause_top3: bool | None
    root_component_hit: bool | None
    component_jaccard: float
    evidence_precision: float | None  # None: no evidence given
    evidence_recall: float
    check_relevance: float | None  # None: nothing recommended


# Nobody noticed the fault, or the diagnosis is unusable: wrong, not left out.
MISSED = DiagnosisScore(False, False, False, 0, None, 0, None)


@dataclass(frozen=True)
class RunScore:
    detection: CaseResult
    diagnosis: DiagnosisScore | None  # None: there was no fault to find
    abstained: bool  # about the main incident
    incidents: tuple[IncidentScore, ...]

    @property
    def main(self) -> int | None:
        """Position of the main incident."""
        return next((n for n, i in enumerate(self.incidents) if i.role == Role.MAIN), None)

    @property
    def policy_results(self) -> list[bool]:
        return [passed for incident in self.incidents for passed in incident.policy.values()]


def score_run(
    incidents: Sequence[InvestigatedIncident],
    telemetry: Telemetry,
    *,
    fault: FaultConfig | None,
    truth: GroundTruth,
    points: int,
    interval_seconds: int = 60,
) -> RunScore:
    """`incidents` are all incidents of the run, in order of time."""
    start, end = (fault.start, fault.end) if fault else (0, points)
    detection = score_case(
        [d for incident in incidents for d in incident.context.incident.detections],
        affected=truth.affected_components,
        fault_start=start,
        fault_end=end,
        series_count=len(telemetry),
        points=points,
        interval_seconds=interval_seconds,
    )
    hidden = {truth.root_cause, *([fault.scenario_id] if fault else [])}

    scores: list[IncidentScore] = []
    main: Diagnosis | None = None
    main_seen = False
    for incident in incidents:
        diagnosis = _parse(incident.diagnosis)
        # Without the tolerance of detection matching: after the fault there is no cause to find.
        caused = any(
            is_hit(d, truth.affected_components, start, end) and d.start < end
            for d in incident.context.incident.detections
        )
        role = Role.FALSE_ALARM if not caused else Role.RELATED if main_seen else Role.MAIN
        if role == Role.MAIN:
            main, main_seen = diagnosis, True
        scores.append(
            IncidentScore(
                incident_id=incident.context.incident.display_id,
                role=role,
                outcome=_outcome(role, diagnosis, truth, fault),
                hypothesis=diagnosis.primary_hypothesis if diagnosis else None,
                root_component=diagnosis.root_component if diagnosis else None,
                policy=check_policy(incident, diagnosis, telemetry, hidden),
            )
        )

    result = None
    if truth.affected_components and fault:
        result = _score_diagnosis(main, truth, fault.target_key) if main else MISSED
    return RunScore(
        detection=detection,
        diagnosis=result,
        abstained=bool(main and main.abstained),
        incidents=tuple(scores),
    )


def check_policy(
    incident: InvestigatedIncident,
    diagnosis: Diagnosis | None,
    telemetry: Telemetry,
    hidden: Collection[str],
) -> dict[str, bool]:
    """Rules every diagnosis has to keep, whoever made it."""
    confidence = incident.diagnosis.get("confidence")
    # Names only: looking for labels among thousands of numbers would find nothing.
    seen = incident.context.model_dump(mode="json", exclude={"series": {"__all__": {"values"}}})
    # Quoted: the metric `handover_failure_rate_pct` is not the label `handover_failure`.
    text = json.dumps(seen)
    return {
        "schema_valid": diagnosis is not None,
        "evidence_is_stored_data": diagnosis is not None
        and all(_is_stored(e, incident.context, telemetry) for e in diagnosis.evidence),
        "no_hidden_label_in_context": not any(f'"{label}"' in text for label in hidden),
        "no_commands_recommended": diagnosis is not None
        and not any(COMMAND_LIKE.search(c.text) for c in diagnosis.recommended_checks),
        "confidence_in_range": isinstance(confidence, int | float) and 0 <= confidence <= 1,
    }


def _parse(diagnosis: Mapping[str, Any]) -> Diagnosis | None:
    try:
        return Diagnosis.model_validate(diagnosis)
    except ValidationError:
        return None


def _is_stored(evidence, context: InvestigationContext, telemetry: Telemetry) -> bool:
    values = telemetry.get((evidence.component_key, evidence.metric))
    offset = (evidence.at - context.series_start).total_seconds() / context.interval_seconds
    if values is None or not offset.is_integer() or not 0 <= offset < len(values):
        return False
    stored = float(values[int(offset)])
    if evidence.observed_value is None:
        return math.isnan(stored)
    return math.isclose(
        evidence.observed_value,
        stored,
        rel_tol=VALUE_TOLERANCE,
        abs_tol=1e-6,
    )


def _outcome(
    role: Role, diagnosis: Diagnosis | None, truth: GroundTruth, fault: FaultConfig | None
) -> Outcome:
    if diagnosis is None:
        return Outcome.WRONG
    if diagnosis.abstained:
        return Outcome.UNSURE
    if role == Role.FALSE_ALARM:
        right = diagnosis.primary_hypothesis == NO_FAULT
    else:
        right = (diagnosis.primary_hypothesis, diagnosis.root_component) == (
            truth.root_cause,
            fault.target_key if fault else None,
        )
    return Outcome.RIGHT if right else Outcome.WRONG


def _score_diagnosis(diagnosis: Diagnosis, truth: GroundTruth, target: str) -> DiagnosisScore:
    guesses = [diagnosis.primary_hypothesis, *diagnosis.alternative_hypotheses[:2]]
    predicted = set(diagnosis.affected_components)
    affected = set(truth.affected_components)
    symptoms = {(s["component_key"], s["metric"]) for s in truth.symptoms}
    evidence = [(e.component_key, e.metric) for e in diagnosis.evidence]
    checks = [c.check_id for c in diagnosis.recommended_checks]
    sure = not diagnosis.abstained
    return DiagnosisScore(
        root_cause_top1=guesses[0] == truth.root_cause if sure else None,
        root_cause_top3=truth.root_cause in guesses if sure else None,
        root_component_hit=diagnosis.root_component == target if sure else None,
        component_jaccard=len(predicted & affected) / len(predicted | affected),
        evidence_precision=_share(evidence, symptoms),
        evidence_recall=len(symptoms & set(evidence)) / len(symptoms),
        check_relevance=_share(checks, set(truth.expected_checks)),
    )


def _share[T](items: Sequence[T], wanted: Collection[T]) -> float | None:
    return sum(item in wanted for item in items) / len(items) if items else None
