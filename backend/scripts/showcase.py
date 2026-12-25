"""The pre-computed showcase (RANOps_AI_PROJECT.md §14): what a first visitor sees at once.

    python -m scripts.seed --showcase

One completed backhaul-degradation run on demo-medium, detected, investigated, and evaluated,
and one completed `full-v1` benchmark. Computed here, on the developer machine, by the same
services the server uses (ADR-12), then marked `is_showcase`: it never expires and the API
cannot change it. Idempotent: an existing showcase is kept, so its links stay valid.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import IncidentStatus, JobStatus
from app.core.seeds import SHOWCASE_SEEDS
from app.models.public import (
    BenchmarkRun,
    Incident,
    NetworkComponent,
    SimulationRun,
    Topology,
)
from app.services.benchmarks import service as benchmarks
from app.services.detection import service as detection
from app.services.detection.engine import DEFAULT_CONFIG
from app.services.evaluation import service as evaluation
from app.services.incidents import service as incidents_service
from app.services.investigation import service as investigation
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.simulation import runs
from app.services.topology.blueprints import DEMO_MEDIUM

SHOWCASE_SEED = SHOWCASE_SEEDS.start + 1
SHOWCASE_LABEL = "Showcase"
SCENARIO_ID = "backhaul_degradation"
TARGET_KEY = "LINK-BH-01"
SUITE = "full-v1"


class RunNow:
    """A job runner without a queue: each job runs as soon as it is submitted."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def submit(self, job, *args, **kwargs) -> None:
        job(self._session, *args, **kwargs)


@dataclass(frozen=True)
class Showcase:
    run_id: uuid.UUID
    benchmark_id: uuid.UUID
    created: bool


def _run(session: Session, settings: Settings) -> uuid.UUID:
    jobs = RunNow(session)
    target = session.scalar(
        select(NetworkComponent.id)
        .join(Topology, Topology.id == NetworkComponent.topology_id)
        .where(Topology.key == DEMO_MEDIUM.key, NetworkComponent.component_key == TARGET_KEY)
    )
    if target is None:
        raise RuntimeError("Seed the topologies first.")
    run, _ = runs.start_run(
        session,
        jobs,
        settings,
        topology_id=None,  # demo-medium
        points=360,
        seed=SHOWCASE_SEED,
        scenario=runs.ScenarioRequest(
            scenario_id=SCENARIO_ID,
            target_component_id=target,
            severity=None,
            duration_points=runs.DEFAULT_FAULT_POINTS,
        ),
    )
    session.refresh(run)
    if run.status != JobStatus.COMPLETED:
        raise RuntimeError(f"The showcase simulation failed: {run.error}")

    detection.start_detection(session, jobs, run, DEFAULT_CONFIG)
    session.refresh(run)
    if run.detection_status != JobStatus.COMPLETED:
        raise RuntimeError("The showcase detection failed.")
    incidents = session.scalars(select(Incident.id).where(Incident.run_id == run.id)).all()
    if not incidents:
        raise RuntimeError("The showcase run has no incident.")
    for incident_id in incidents:
        investigation.investigate(
            session, incident_id, DemoInvestigationProvider(), settings.abstain_threshold
        )
    evaluation.evaluate(session, run.id)
    # A finished example: its incidents must not count as active ones forever.
    for incident_id in incidents:
        incidents_service.set_status(session, incident_id, IncidentStatus.RESOLVED)

    # Last, because every step above refuses a showcase run.
    run.is_showcase = True
    run.expires_at = None
    run.label = SHOWCASE_LABEL
    session.commit()
    return run.id


def _benchmark(session: Session, settings: Settings, commit: str | None) -> uuid.UUID:
    view = benchmarks.start_benchmark(
        session,
        RunNow(session),
        suite_name=SUITE,
        detectors=DEFAULT_CONFIG,
        abstain_threshold=settings.abstain_threshold,
        commit=commit,
    )
    benchmark = session.get(BenchmarkRun, view.benchmark.id)
    if benchmark is None or benchmark.status != JobStatus.COMPLETED:
        raise RuntimeError("The showcase benchmark failed.")
    session.execute(
        update(BenchmarkRun).where(BenchmarkRun.id == benchmark.id).values(is_showcase=True)
    )
    session.commit()
    return benchmark.id


def seed_showcase(session: Session, settings: Settings, commit: str | None = None) -> Showcase:
    run_id = session.scalar(select(SimulationRun.id).where(SimulationRun.is_showcase).limit(1))
    benchmark_id = session.scalar(select(BenchmarkRun.id).where(BenchmarkRun.is_showcase).limit(1))
    created = run_id is None or benchmark_id is None
    if run_id is None:
        run_id = _run(session, settings)
    if benchmark_id is None:
        benchmark_id = _benchmark(session, settings, commit)
    return Showcase(run_id=run_id, benchmark_id=benchmark_id, created=created)
