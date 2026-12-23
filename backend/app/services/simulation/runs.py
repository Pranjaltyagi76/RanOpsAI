"""Simulation run lifecycle: create, execute, read, expire."""

import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import FaultSeverity, JobStatus
from app.core.errors import AppError, NotFoundError
from app.core.seeds import VISITOR_SEEDS
from app.core.versions import SIM_VERSION
from app.models.public import SimulationRun, Topology
from app.services.evaluation import writer
from app.services.faults.injector import FaultConfig, inject
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.jobs.runner import JobRunner
from app.services.simulation import telemetry
from app.services.simulation.generator import SimComponent, SimTopology, generate_normal
from app.services.topology import service as topology_service
from app.services.topology.blueprints import DEMO_MEDIUM

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60
DEFAULT_POINTS = 360
WARMUP_POINTS = 180
DEFAULT_FAULT_POINTS = 60
MIN_FAULT_POINTS = 10
MAX_FAULT_POINTS = 180
# Shortest run that still fits the warm-up and a default fault window.
MIN_POINTS = WARMUP_POINTS + DEFAULT_FAULT_POINTS
NORMAL_RUN_LABEL = "Normal operation"
# The same for every scenario, the no-fault control included: labels are public.
SCENARIO_RUN_LABEL = "Scenario run"
MYSTERY_RUN_LABEL = "Mystery incident"
MYSTERY_FAULT_POINTS = (30, 60, 90, 120)

RunRow = tuple[SimulationRun, Topology]


@dataclass(frozen=True)
class ScenarioRequest:
    """What a visitor asks to inject."""

    scenario_id: str
    target_component_id: uuid.UUID
    severity: FaultSeverity | None  # None: medium, if the scenario has it
    duration_points: int


def start_run(
    session: Session,
    jobs: JobRunner,
    settings: Settings,
    *,
    topology_id: uuid.UUID | None,
    points: int,
    seed: int | None,
    scenario: ScenarioRequest | None = None,
    mystery: bool = False,
) -> RunRow:
    """Only a mystery may leave the topology open."""
    if points > settings.max_run_points:
        raise AppError(
            f"A run can have at most {settings.max_run_points} points.",
            code="run_too_long",
            status_code=422,
        )
    topology = (
        session.get(Topology, topology_id)
        if topology_id
        else session.scalar(select(Topology).where(Topology.key == DEMO_MEDIUM.key))
    )
    if topology is None:
        raise NotFoundError("Topology not found.", code="topology_not_found")
    if mystery:
        fault = _mystery(session, topology, points)
    else:
        fault = _fault_config(session, topology, points, scenario) if scenario else None

    delete_expired_runs(session)
    visitor_runs = session.scalar(
        select(func.count()).select_from(SimulationRun).where(~SimulationRun.is_showcase)
    )
    if (visitor_runs or 0) >= settings.max_visitor_runs:
        session.commit()  # keep the clean-up
        raise AppError(
            "The demo is full right now. Runs are deleted after "
            f"{settings.run_ttl_hours} hours, so please try again later.",
            code="run_capacity_reached",
            status_code=503,
        )

    run = SimulationRun(
        topology_id=topology.id,
        label=MYSTERY_RUN_LABEL if mystery else SCENARIO_RUN_LABEL if fault else NORMAL_RUN_LABEL,
        is_mystery=mystery,
        random_seed=seed if seed is not None else _random_seed(),
        simulator_version=SIM_VERSION,
        run_parameters={"points": points, "interval_seconds": INTERVAL_SECONDS},
        expires_at=datetime.now(UTC) + timedelta(hours=settings.run_ttl_hours),
    )
    session.add(run)
    session.commit()
    # The fault travels with the job, not with the run: runs are public.
    jobs.submit(execute_run, run.id, fault)
    return run, topology


def _fault_config(
    session: Session, topology: Topology, points: int, request: ScenarioRequest
) -> FaultConfig:
    scenario = SCENARIOS_BY_ID.get(request.scenario_id)
    if scenario is None:
        raise NotFoundError("Scenario not found.", code="scenario_not_found")
    components = topology_service.get_topology(session, topology.id).components
    target = components.get(request.target_component_id)
    if target is None:
        raise NotFoundError("Component not found in this topology.", code="component_not_found")
    if not scenario.accepts(target.component_type, target.link_type):
        raise AppError(
            f"{scenario.name} cannot be injected into {target.component_key}.",
            code="target_not_eligible",
            status_code=422,
        )
    end = WARMUP_POINTS + request.duration_points
    if end > points:
        raise AppError(
            f"The scenario starts at point {WARMUP_POINTS} and must end within the run: "
            f"use at least {end} points or a shorter duration.",
            code="fault_window_too_long",
            status_code=422,
        )
    options = scenario.severity_options
    default = FaultSeverity.MEDIUM if FaultSeverity.MEDIUM in options else options[0]
    severity = request.severity or default
    if severity not in options:
        raise AppError(
            f"{scenario.name} only comes in: {', '.join(options)}.",
            code="severity_not_available",
            status_code=422,
        )
    return FaultConfig(scenario.id, target.component_key, severity, WARMUP_POINTS, end)


def _mystery(session: Session, topology: Topology, points: int) -> FaultConfig:
    """Any scenario, the harmless one included.

    Not derived from the run seed: that is public, so anybody could work out the answer.
    """
    components = topology_service.get_topology(session, topology.id).components.values()
    scenario = secrets.choice(list(SCENARIOS_BY_ID.values()))
    targets = [
        c.component_key for c in components if scenario.accepts(c.component_type, c.link_type)
    ]
    durations = [d for d in MYSTERY_FAULT_POINTS if WARMUP_POINTS + d <= points]
    return FaultConfig(
        scenario.id,
        secrets.choice(targets),
        secrets.choice(scenario.severity_options),
        WARMUP_POINTS,
        WARMUP_POINTS + secrets.choice(durations),
    )


def _random_seed() -> int:
    return VISITOR_SEEDS.start + secrets.randbelow(len(VISITOR_SEEDS))


def execute_run(session: Session, run_id: uuid.UUID, fault: FaultConfig | None = None) -> None:
    """Job: generate a run's telemetry, inject the fault if there is one, and store both."""
    run = session.get(SimulationRun, run_id)
    if run is None or run.status != JobStatus.QUEUED:
        return
    run.status = JobStatus.RUNNING.value
    run.stage = "simulating"
    run.started_at = datetime.now(UTC)
    session.commit()

    started = time.perf_counter()
    try:
        loaded = topology_service.get_topology(session, run.topology_id)
        topology = to_sim_topology(loaded)
        series = generate_normal(topology, run.random_seed, run.run_parameters["points"])
        if fault is not None:
            injection = inject(series, topology, fault, run.random_seed)
            series = injection.telemetry
            writer.record_run_fault(session, run.id, fault, injection.parameters)
            writer.record_ground_truth(session, run.id, fault.scenario_id, injection.truth)
        telemetry.store(session, run, loaded, series)
        run.status = JobStatus.COMPLETED.value
    except Exception:
        logger.exception("simulation failed", extra={"run_id": str(run_id)})
        session.rollback()
        run.status = JobStatus.FAILED.value
        run.error = "The simulation failed unexpectedly."
    run.stage = None
    run.completed_at = datetime.now(UTC)
    session.commit()
    logger.info(
        "simulation finished",
        extra={
            "run_id": str(run_id),
            "status": run.status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )


def to_sim_topology(loaded: topology_service.LoadedTopology) -> SimTopology:
    return SimTopology(
        key=loaded.summary.key,
        components=tuple(
            SimComponent(c.component_key, c.component_type, c.link_type)
            for c in loaded.components.values()
        ),
        graph=loaded.key_graph,
    )


def list_runs(session: Session, *, limit: int, offset: int) -> tuple[list[RunRow], int]:
    total = session.scalar(
        select(func.count()).select_from(SimulationRun).where(SimulationRun.not_expired())
    )
    rows = session.execute(
        select(SimulationRun, Topology)
        .join(Topology, Topology.id == SimulationRun.topology_id)
        .where(SimulationRun.not_expired())
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id)
        .limit(limit)
        .offset(offset)
    )
    return [(run, topology) for run, topology in rows], total or 0


def get_run(session: Session, run_id: uuid.UUID) -> RunRow:
    row = session.execute(
        select(SimulationRun, Topology)
        .join(Topology, Topology.id == SimulationRun.topology_id)
        .where(SimulationRun.id == run_id, SimulationRun.not_expired())
    ).one_or_none()
    if row is None:
        raise NotFoundError("Run not found. It may have expired.", code="run_not_found")
    return row[0], row[1]


def newest_completed(session: Session) -> RunRow | None:
    row = session.execute(
        select(SimulationRun, Topology)
        .join(Topology, Topology.id == SimulationRun.topology_id)
        .where(SimulationRun.not_expired(), SimulationRun.status == JobStatus.COMPLETED.value)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id)
        .limit(1)
    ).one_or_none()
    return row and (row[0], row[1])


def delete_expired_runs(session: Session) -> int:
    """Telemetry, results, and hidden data go with the run (ON DELETE CASCADE)."""
    return session.execute(
        delete(SimulationRun).where(
            ~SimulationRun.is_showcase, SimulationRun.expires_at <= func.now()
        )
    ).rowcount
