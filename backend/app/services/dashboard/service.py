"""Numbers for the start page, over all runs that have not expired."""

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.orm import Session

from app.core.enums import ComponentType, IncidentSeverity, IncidentStatus, JobStatus
from app.models.public import (
    BenchmarkRun,
    DetectionResult,
    NetworkComponent,
    SimulationRun,
    TelemetrySeries,
)
from app.services.incidents import service as incidents
from app.services.incidents.service import IncidentFilter, IncidentView
from app.services.simulation import runs
from app.services.simulation.runs import RunRow

LISTED = 5
UNRESOLVED = (IncidentStatus.OPEN, IncidentStatus.INVESTIGATING)
SEVERE = (IncidentSeverity.HIGH, IncidentSeverity.CRITICAL)


@dataclass(frozen=True)
class NetworkHealth:
    """Averages over one whole run. Points that were not reported do not count."""

    run: RunRow
    availability_pct: float | None  # all components
    # What users notice: only their own metrics count, not those of single links.
    latency_ms: float | None
    packet_loss_pct: float | None


@dataclass(frozen=True)
class Showcase:
    """The pre-computed example (scripts/showcase.py), featured for first-time visitors."""

    run: RunRow
    incident: IncidentView | None
    benchmark_id: uuid.UUID | None


@dataclass(frozen=True)
class Overview:
    simulations: int
    unresolved_incidents: int
    anomalies: int
    network: NetworkHealth | None  # of the newest completed run
    latest_runs: list[RunRow]
    severe_incidents: list[IncidentView]
    showcase: Showcase | None


def get_overview(session: Session) -> Overview:
    latest_runs, simulations = runs.list_runs(session, limit=LISTED, offset=0)
    severe, _ = incidents.list_incidents(
        session, IncidentFilter(severities=SEVERE, statuses=UNRESOLVED), limit=LISTED, offset=0
    )
    newest = runs.newest_completed(session)
    return Overview(
        simulations=simulations,
        unresolved_incidents=incidents.count_incidents(
            session, IncidentFilter(statuses=UNRESOLVED)
        ),
        anomalies=_count_anomalies(session),
        network=newest and _network_health(session, newest),
        latest_runs=latest_runs,
        severe_incidents=severe,
        showcase=_showcase(session),
    )


def _showcase(session: Session) -> Showcase | None:
    run_id = session.scalar(
        select(SimulationRun.id)
        .where(SimulationRun.is_showcase)
        .order_by(SimulationRun.created_at)
        .limit(1)
    )
    if run_id is None:
        return None
    first, _ = incidents.list_incidents(session, IncidentFilter(run_id=run_id), limit=1, offset=0)
    benchmark_id = session.scalar(
        select(BenchmarkRun.id)
        .where(BenchmarkRun.is_showcase)
        .order_by(BenchmarkRun.created_at)
        .limit(1)
    )
    return Showcase(
        run=runs.get_run(session, run_id),
        incident=first[0] if first else None,
        benchmark_id=benchmark_id,
    )


def _count_anomalies(session: Session) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(DetectionResult)
            .join(SimulationRun, SimulationRun.id == DetectionResult.run_id)
            .where(
                SimulationRun.not_expired(),
                SimulationRun.detection_status == JobStatus.COMPLETED.value,
            )
        )
        or 0
    )


def _network_health(session: Session, row: RunRow) -> NetworkHealth:
    run, _ = row
    # One row per point, from the arrays that hold a whole series each.
    points = func.unnest(TelemetrySeries.values).table_valued("value").render_derived()
    averages = dict(
        session.execute(
            select(TelemetrySeries.metric_name, func.avg(points.c.value))
            .join(NetworkComponent, NetworkComponent.id == TelemetrySeries.component_id)
            .join(points, true())
            .where(
                TelemetrySeries.run_id == run.id,
                or_(
                    TelemetrySeries.metric_name == "availability",
                    and_(
                        NetworkComponent.component_type == ComponentType.UE_GROUP.value,
                        TelemetrySeries.metric_name.in_(("latency_ms", "packet_loss_pct")),
                    ),
                ),
            )
            .group_by(TelemetrySeries.metric_name)
        ).all()
    )
    return NetworkHealth(
        run=row,
        availability_pct=averages.get("availability"),
        latency_ms=averages.get("latency_ms"),
        packet_loss_pct=averages.get("packet_loss_pct"),
    )
