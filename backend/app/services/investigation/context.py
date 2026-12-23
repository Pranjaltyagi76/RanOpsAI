"""Everything an investigation may look at (context/system_design.md §6.1).

Built from detections, telemetry, and topology alone. Nothing here can hold a run label, a
scenario, or a fault setting, and the database reader selects single columns to keep it that way.
"""

import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

import numpy as np
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ComponentType, LinkType
from app.core.errors import NotFoundError
from app.models.public import DetectionResult, Incident, SimulationRun, TelemetrySeries
from app.services.incidents.service import display_id
from app.services.topology import service as topology_service
from app.services.topology.graph import TopologyGraph


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ObservedDetection(_Frozen):
    component_key: str
    # Most telling first; several when a detector judged all metrics together.
    metrics: tuple[str, ...]
    detector: str
    # Point indices, both inclusive.
    start: int
    end: int


class ObservedIncident(_Frozen):
    display_id: str
    detections: tuple[ObservedDetection, ...]

    @property
    def start(self) -> int:
        return min(d.start for d in self.detections)

    @property
    def end(self) -> int:
        return max(d.end for d in self.detections)

    @property
    def component_keys(self) -> set[str]:
        return {d.component_key for d in self.detections}


class ObservedSeries(_Frozen):
    component_key: str
    metric: str
    values: tuple[float | None, ...]


class ObservedComponent(_Frozen):
    key: str
    component_type: ComponentType
    link_type: LinkType | None


class InvestigationContext(_Frozen):
    incident: ObservedIncident
    series: tuple[ObservedSeries, ...]
    components: tuple[ObservedComponent, ...]
    edges: tuple[tuple[str, str], ...]
    series_start: datetime
    interval_seconds: int

    def time_at(self, point: int) -> datetime:
        return self.series_start + point * timedelta(seconds=self.interval_seconds)

    def graph(self) -> TopologyGraph[str]:
        return TopologyGraph((c.key for c in self.components), self.edges)


def relevant_components(
    affected: set[str], components: Mapping[str, ComponentType], graph: TopologyGraph[str]
) -> set[str]:
    """Affected components, what surrounds them, and what else shows where the cause is.

    That is the way up to the core, every user group behind them, and the other cells of the same
    DU, which take over the users of a failed cell.
    """
    wanted: set[str] = set()
    for start in affected:
        upstream, downstream = graph.upstream(start), graph.downstream(start)
        wanted |= {key for key in components if graph.hop_distance(start, key) in (0, 1)}
        wanted |= upstream.keys()
        wanted |= {key for key in downstream if components[key] == ComponentType.UE_GROUP}
        if components[start] == ComponentType.CELL:
            wanted |= neighbour_cells(start, components, graph)
    return wanted


def neighbour_cells(
    cell: str, components: Mapping[str, ComponentType], graph: TopologyGraph[str]
) -> set[str]:
    """The other cells of the same DU."""
    return {
        key
        for du in graph.upstream(cell)
        if components[du] == ComponentType.DU
        for key in graph.downstream(du)
        if components[key] == ComponentType.CELL and key != cell
    }


def load(session: Session, incident_id: uuid.UUID) -> InvestigationContext:
    incident = session.execute(
        select(Incident.number, Incident.run_id, SimulationRun.topology_id)
        .join(SimulationRun, SimulationRun.id == Incident.run_id)
        .where(Incident.id == incident_id, SimulationRun.not_expired())
    ).one_or_none()
    if incident is None:
        raise NotFoundError(
            "Incident not found. Its run may have expired.", code="incident_not_found"
        )
    topology = topology_service.get_topology(session, incident.topology_id)
    keys = {id_: c.component_key for id_, c in topology.components.items()}

    detections = [
        ObservedDetection(
            component_key=keys[row.component_id],
            metrics=tuple(f["metric"] for f in row.evidence["features"]) or (row.metric_name,),
            detector=row.detector_name,
            start=row.window_start,
            end=row.window_end,
        )
        for row in session.execute(
            select(
                DetectionResult.component_id,
                DetectionResult.metric_name,
                DetectionResult.detector_name,
                DetectionResult.window_start,
                DetectionResult.window_end,
                DetectionResult.evidence,
            ).where(DetectionResult.incident_id == incident_id)
        )
    ]
    wanted = relevant_components(
        {d.component_key for d in detections},
        {c.component_key: c.component_type for c in topology.components.values()},
        topology.key_graph,
    )
    rows = session.execute(
        select(
            TelemetrySeries.component_id,
            TelemetrySeries.metric_name,
            TelemetrySeries.values,
            TelemetrySeries.start_at,
            TelemetrySeries.interval_seconds,
        ).where(
            TelemetrySeries.run_id == incident.run_id,
            TelemetrySeries.component_id.in_([id_ for id_, key in keys.items() if key in wanted]),
        )
    ).all()
    return build(
        display_id(incident.number),
        detections,
        {(keys[row.component_id], row.metric_name): row.values for row in rows},
        components=[
            ObservedComponent(
                key=c.component_key, component_type=c.component_type, link_type=c.link_type
            )
            for c in topology.components.values()
        ],
        edges=[(keys[edge.source], keys[edge.target]) for edge in topology.edges],
        series_start=rows[0].start_at,
        interval_seconds=rows[0].interval_seconds,
    )


def build(
    incident_id: str,
    detections: Sequence[ObservedDetection],
    telemetry: Mapping[tuple[str, str], Sequence[float | None] | np.ndarray],
    *,
    components: Sequence[ObservedComponent],
    edges: Sequence[tuple[str, str]],
    series_start: datetime,
    interval_seconds: int,
) -> InvestigationContext:
    """Context from plain values, in an order that does not depend on the source."""
    return InvestigationContext(
        incident=ObservedIncident(
            display_id=incident_id,
            detections=tuple(
                sorted(detections, key=lambda d: (d.start, d.component_key, d.metrics, d.detector))
            ),
        ),
        series=tuple(
            ObservedSeries(
                component_key=component_key,
                metric=metric,
                values=tuple(None if v is None or v != v else float(v) for v in values),
            )
            for (component_key, metric), values in sorted(telemetry.items(), key=lambda i: i[0])
        ),
        components=tuple(sorted(components, key=lambda c: c.key)),
        edges=tuple(sorted(edges)),
        series_start=series_start,
        interval_seconds=interval_seconds,
    )
