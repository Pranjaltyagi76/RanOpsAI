"""Incidents: created by the detection job, then read and worked on by users."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, delete, func, insert, select
from sqlalchemy.orm import Session

from app.core.enums import ComponentStatus, IncidentSeverity, IncidentStatus
from app.core.errors import AppError, NotFoundError
from app.models.public import (
    DetectionResult,
    Incident,
    Investigation,
    NetworkComponent,
    SimulationRun,
    Topology,
)
from app.services.detection.types import Detection
from app.services.incidents import description
from app.services.incidents.grouping import group_detections
from app.services.simulation import telemetry
from app.services.topology import service as topology_service
from app.services.topology.service import ComponentView, LoadedTopology

# A resolved incident has to be reopened before work on it can start again.
TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    IncidentStatus.OPEN: frozenset({IncidentStatus.INVESTIGATING, IncidentStatus.RESOLVED}),
    IncidentStatus.INVESTIGATING: frozenset({IncidentStatus.OPEN, IncidentStatus.RESOLVED}),
    IncidentStatus.RESOLVED: frozenset({IncidentStatus.OPEN}),
}


@dataclass(frozen=True)
class IncidentFilter:
    run_id: uuid.UUID | None = None
    severities: tuple[IncidentSeverity, ...] = ()  # empty: any
    statuses: tuple[IncidentStatus, ...] = ()
    component_key: str | None = None
    # Incidents that were active at some moment of this simulated time range.
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True)
class IncidentView:
    incident: Incident
    run: SimulationRun
    topology: Topology
    components: list[ComponentView]  # nearest to the core first
    detection_count: int
    investigation: Investigation | None  # the latest one


@dataclass(frozen=True)
class AffectedComponent:
    component: ComponentView
    severity: IncidentSeverity
    detection_count: int
    started_at: datetime
    ended_at: datetime


def display_id(number: int) -> str:
    return f"INC-{number:04d}"


def replace_incidents(
    session: Session, run: SimulationRun, topology: LoadedTopology, detections: Sequence[Detection]
) -> list[tuple[uuid.UUID, Detection]]:
    """Group detections into new incidents; returns every detection with its incident's id.

    The run's earlier incidents and the detections in them are deleted.
    """
    session.execute(delete(Incident).where(Incident.run_id == run.id))
    graph = topology.key_graph
    ids = {c.component_key: c.id for c in topology.components.values()}

    rows, assigned = [], []
    for number, group in enumerate(group_detections(detections, graph), start=1):
        incident_id = uuid.uuid4()
        rows.append(
            {
                "id": incident_id,
                "run_id": run.id,
                "number": number,
                "title": description.title(group, graph),
                "summary": description.summary(group, graph),
                "severity": description.worst(group).value,
                "status": IncidentStatus.OPEN.value,
                "started_at": telemetry.time_at(run, min(d.start for d in group)),
                "ended_at": telemetry.time_at(run, max(d.end for d in group)),
                "component_ids": [
                    str(ids[key]) for key in description.upstream_first(group, graph)
                ],
            }
        )
        assigned += [(incident_id, detection) for detection in group]
    if rows:
        session.execute(insert(Incident), rows)
    return assigned


def list_incidents(
    session: Session, wanted: IncidentFilter, *, limit: int, offset: int
) -> tuple[list[IncidentView], int]:
    """Newest run first; within a run in order of time."""
    rows = session.execute(
        _select_views()
        .where(*_conditions(wanted))
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id, Incident.number)
        .limit(limit)
        .offset(offset)
    ).all()
    return [_view(session, *row) for row in rows], count_incidents(session, wanted)


def count_incidents(session: Session, wanted: IncidentFilter) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Incident)
            .join(SimulationRun, SimulationRun.id == Incident.run_id)
            .where(*_conditions(wanted))
        )
        or 0
    )


def get_incident(session: Session, incident_id: uuid.UUID) -> IncidentView:
    row = session.execute(
        _select_views().where(Incident.id == incident_id, SimulationRun.not_expired())
    ).one_or_none()
    if row is None:
        raise NotFoundError(
            "Incident not found. Its run may have expired.", code="incident_not_found"
        )
    return _view(session, *row)


def affected_components(session: Session, view: IncidentView) -> list[AffectedComponent]:
    """What was detected per component, in the order of `view.components`."""
    found: dict[uuid.UUID, list[DetectionResult]] = {c.id: [] for c in view.components}
    for detection in session.scalars(
        select(DetectionResult).where(DetectionResult.incident_id == view.incident.id)
    ):
        found[detection.component_id].append(detection)

    ranks = list(IncidentSeverity)
    return [
        AffectedComponent(
            component=component,
            severity=max(
                (IncidentSeverity(d.evidence["severity"]) for d in found[component.id]),
                key=ranks.index,
            ),
            detection_count=len(found[component.id]),
            started_at=telemetry.time_at(
                view.run, min(d.window_start for d in found[component.id])
            ),
            ended_at=telemetry.time_at(view.run, max(d.window_end for d in found[component.id])),
        )
        for component in view.components
    ]


def set_status(session: Session, incident_id: uuid.UUID, status: IncidentStatus) -> IncidentView:
    """Change the status; setting the current one again changes nothing."""
    # Locked, so that two people changing it at once are checked one after the other.
    session.execute(select(Incident.id).where(Incident.id == incident_id).with_for_update())
    view = get_incident(session, incident_id)
    session.refresh(view.incident)
    current = IncidentStatus(view.incident.status)
    if view.run.is_showcase:
        raise AppError(
            "The showcase cannot be changed.", code="showcase_read_only", status_code=409
        )
    if status != current:
        if status not in TRANSITIONS[current]:
            raise AppError(
                f"An incident cannot go from {current} to {status}.",
                code="invalid_status_transition",
                status_code=409,
                details={"allowed": sorted(TRANSITIONS[current])},
            )
        view.incident.status = status.value
    session.commit()
    return view


def component_statuses(session: Session, run: SimulationRun) -> dict[uuid.UUID, ComponentStatus]:
    """Components that are not normal, judged by the run's unresolved incidents."""
    rows = session.execute(
        select(
            DetectionResult.component_id,
            func.bool_or(
                DetectionResult.evidence["severity"].astext == IncidentSeverity.CRITICAL.value
            ),
        )
        .join(Incident, Incident.id == DetectionResult.incident_id)
        .where(Incident.run_id == run.id, Incident.status != IncidentStatus.RESOLVED.value)
        .group_by(DetectionResult.component_id)
    )
    return {
        component_id: ComponentStatus.CRITICAL if critical else ComponentStatus.DEGRADED
        for component_id, critical in rows
    }


def _conditions(wanted: IncidentFilter) -> list[ColumnElement[bool]]:
    conditions = [SimulationRun.not_expired()]
    if wanted.run_id is not None:
        conditions.append(Incident.run_id == wanted.run_id)
    if wanted.severities:
        conditions.append(Incident.severity.in_([s.value for s in wanted.severities]))
    if wanted.statuses:
        conditions.append(Incident.status.in_([s.value for s in wanted.statuses]))
    if wanted.component_key is not None:
        conditions.append(
            select(DetectionResult.id)
            .join(NetworkComponent, NetworkComponent.id == DetectionResult.component_id)
            .where(
                DetectionResult.incident_id == Incident.id,
                NetworkComponent.component_key == wanted.component_key,
            )
            .exists()
        )
    if wanted.start is not None:
        conditions.append(Incident.ended_at >= wanted.start)
    if wanted.end is not None:
        conditions.append(Incident.started_at <= wanted.end)
    return conditions


def _select_views():
    detection_count = (
        select(func.count())
        .where(DetectionResult.incident_id == Incident.id)
        .correlate(Incident)
        .scalar_subquery()
    )
    latest_investigation = (
        select(Investigation.id)
        .where(Investigation.incident_id == Incident.id)
        .order_by(Investigation.created_at.desc())
        .limit(1)
        .correlate(Incident)
        .scalar_subquery()
    )
    return (
        select(Incident, SimulationRun, Topology, detection_count, Investigation)
        .join(SimulationRun, SimulationRun.id == Incident.run_id)
        .join(Topology, Topology.id == SimulationRun.topology_id)
        .outerjoin(Investigation, Investigation.id == latest_investigation)
    )


def _view(
    session: Session,
    incident: Incident,
    run: SimulationRun,
    topology: Topology,
    count: int,
    investigation: Investigation | None,
) -> IncidentView:
    components = topology_service.get_topology(session, topology.id).components
    return IncidentView(
        incident=incident,
        run=run,
        topology=topology,
        components=[components[uuid.UUID(id_)] for id_ in incident.component_ids],
        detection_count=count,
        investigation=investigation,
    )
