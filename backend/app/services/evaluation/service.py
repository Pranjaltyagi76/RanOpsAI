"""Evaluates stored runs. Nothing about the truth is returned before a run has been evaluated."""

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import FaultSeverity, JobStatus
from app.core.errors import AppError, NotFoundError
from app.core.versions import SCORING_VERSION
from app.models.public import EvaluationResult, Incident, Investigation, SimulationRun
from app.services.evaluation import repository
from app.services.evaluation.scoring import NOTHING_WRONG, InvestigatedIncident, score_run
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.incidents.service import display_id
from app.services.investigation import context
from app.services.simulation import runs, telemetry
from app.services.topology import service as topology_service


@dataclass(frozen=True)
class RevealedTruth:
    root_cause: str
    affected_component_keys: list[str]
    # None when the run was started without a scenario.
    scenario_id: str | None = None
    scenario_name: str | None = None
    target_component_key: str | None = None
    severity: FaultSeverity | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None


@dataclass(frozen=True)
class Evaluation:
    run_id: uuid.UUID
    created_at: datetime
    scoring_version: str
    truth: RevealedTruth
    scores: dict[str, Any]


def evaluate(session: Session, run_id: uuid.UUID) -> Evaluation:
    """Score a run once all its incidents are investigated; asking again changes nothing."""
    run, _ = runs.get_run(session, run_id)
    if run.detection_status != JobStatus.COMPLETED:
        raise _detection_not_completed()
    stored = _stored(session, run)
    if stored is not None and stored.scoring_version == SCORING_VERSION:
        return _reveal(session, run, stored)
    if run.is_showcase:
        raise AppError(
            "The showcase cannot be changed.", code="showcase_read_only", status_code=409
        )

    investigations = _investigations(session, run)
    truth = repository.load_truth(session, run.id)
    fault, expected = truth or (None, NOTHING_WRONG)
    topology = topology_service.get_topology(session, run.topology_id)
    score = score_run(
        [
            InvestigatedIncident(context.load(session, i.incident_id), i.diagnosis)
            for i in investigations
        ],
        telemetry.load(session, run, topology),
        fault=fault,
        truth=expected,
        points=run.run_parameters["points"],
        interval_seconds=run.run_parameters["interval_seconds"],
    )
    values = {
        "investigation_id": None if score.main is None else investigations[score.main].id,
        "scoring_version": SCORING_VERSION,
        "detected_at": run.detected_at,
        "metrics": asdict(score),
    }
    try:
        session.execute(
            insert(EvaluationResult)
            .values(id=uuid.uuid4(), run_id=run.id, **values)
            .on_conflict_do_update(index_elements=["run_id"], set_=values)
        )
        session.commit()
    except IntegrityError as error:
        # Detection ran again meanwhile and replaced the incidents.
        session.rollback()
        raise _detection_not_completed() from error
    return get_evaluation(session, run_id)


def get_evaluation(session: Session, run_id: uuid.UUID) -> Evaluation:
    run, _ = runs.get_run(session, run_id)
    stored = _stored(session, run)
    if stored is None:
        raise NotFoundError("This run has not been evaluated yet.", code="evaluation_not_found")
    return _reveal(session, run, stored)


def _stored(session: Session, run: SimulationRun) -> EvaluationResult | None:
    """The run's scores, unless they belong to an earlier detection."""
    if run.detection_status != JobStatus.COMPLETED:
        return None
    return session.scalar(
        select(EvaluationResult)
        .where(EvaluationResult.run_id == run.id, EvaluationResult.detected_at == run.detected_at)
        .execution_options(populate_existing=True)
    )


def _investigations(session: Session, run: SimulationRun) -> list[Investigation]:
    """The latest investigation of every incident, in order of time."""
    latest: dict[int, Investigation | None] = {}
    for number, investigation in session.execute(
        select(Incident.number, Investigation)
        .outerjoin(Investigation, Investigation.incident_id == Incident.id)
        .where(Incident.run_id == run.id)
        .order_by(Incident.number, Investigation.created_at)
    ):
        latest[number] = investigation
    open_ = [display_id(number) for number, found in latest.items() if found is None]
    if open_:
        raise AppError(
            "Investigate every incident of this run first: the answer is revealed only afterwards.",
            code="investigation_incomplete",
            status_code=409,
            details={"incidents": open_},
        )
    return [found for found in latest.values() if found is not None]


def _reveal(session: Session, run: SimulationRun, stored: EvaluationResult) -> Evaluation:
    truth = repository.load_truth(session, run.id)
    if truth is None:
        revealed = RevealedTruth(NOTHING_WRONG.root_cause, [])
    else:
        fault, expected = truth
        revealed = RevealedTruth(
            root_cause=expected.root_cause,
            affected_component_keys=list(expected.affected_components),
            scenario_id=fault.scenario_id,
            scenario_name=SCENARIOS_BY_ID[fault.scenario_id].name,
            target_component_key=fault.target_key,
            severity=fault.severity,
            started_at=telemetry.time_at(run, fault.start),
            ended_at=telemetry.time_at(run, fault.end),
        )
    return Evaluation(run.id, stored.created_at, stored.scoring_version, revealed, stored.metrics)


def _detection_not_completed() -> AppError:
    return AppError(
        "Detection has not finished for this run.", code="detection_not_completed", status_code=409
    )
