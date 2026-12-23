"""Read-only topology endpoints. Topologies are created only by the seed script.

All runs share a topology, so component status exists only per run: pass `run_id` to get the state
of the network in that run. Without it every component is normal.
"""

import uuid

from fastapi import APIRouter

from app.api.deps import DbSession
from app.core.enums import ComponentStatus
from app.core.errors import AppError
from app.schemas.common import Limit, Offset, Page
from app.schemas.topology import (
    ComponentDetailResponse,
    ComponentResponse,
    EdgeResponse,
    RelatedComponentResponse,
    TopologyDetailResponse,
    TopologyGraphResponse,
    TopologySummaryResponse,
)
from app.services.incidents import service as incidents
from app.services.simulation import runs
from app.services.topology import service

router = APIRouter(tags=["topology"])


@router.get("/topologies", response_model=Page[TopologySummaryResponse])
def list_topologies(
    session: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Page[TopologySummaryResponse]:
    summaries, total = service.list_topologies(session, limit=limit, offset=offset)
    items = [TopologySummaryResponse.model_validate(summary) for summary in summaries]
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/topologies/{topology_id}", response_model=TopologyDetailResponse)
def get_topology(topology_id: uuid.UUID, session: DbSession) -> TopologyDetailResponse:
    loaded = service.get_topology(session, topology_id)
    summary = TopologySummaryResponse.model_validate(loaded.summary)
    return TopologyDetailResponse(**summary.model_dump(), component_counts=loaded.component_counts)


@router.get("/topologies/{topology_id}/graph", response_model=TopologyGraphResponse)
def get_topology_graph(
    topology_id: uuid.UUID, session: DbSession, run_id: uuid.UUID | None = None
) -> TopologyGraphResponse:
    loaded = service.get_topology(session, topology_id)
    statuses = _statuses(session, topology_id, run_id)
    return TopologyGraphResponse(
        topology=TopologySummaryResponse.model_validate(loaded.summary),
        nodes=[_component(c, statuses) for c in loaded.components.values()],
        edges=[EdgeResponse.model_validate(edge) for edge in loaded.edges],
    )


@router.get("/components/{component_id}", response_model=ComponentDetailResponse)
def get_component(
    component_id: uuid.UUID, session: DbSession, run_id: uuid.UUID | None = None
) -> ComponentDetailResponse:
    detail = service.get_component(session, component_id)
    component = _component(detail.component, _statuses(session, detail.topology.id, run_id))
    return ComponentDetailResponse(
        **component.model_dump(),
        topology_id=detail.topology.id,
        topology_key=detail.topology.key,
        upstream=[_related(item) for item in detail.upstream],
        downstream=[_related(item) for item in detail.downstream],
    )


def _statuses(
    session: DbSession, topology_id: uuid.UUID, run_id: uuid.UUID | None
) -> dict[uuid.UUID, ComponentStatus]:
    if run_id is None:
        return {}
    run, _ = runs.get_run(session, run_id)
    if run.topology_id != topology_id:
        raise AppError(
            "This run uses another topology.", code="run_topology_mismatch", status_code=422
        )
    return incidents.component_statuses(session, run)


def _component(
    component: service.ComponentView, statuses: dict[uuid.UUID, ComponentStatus]
) -> ComponentResponse:
    return ComponentResponse(
        id=component.id,
        component_key=component.component_key,
        name=component.name,
        component_type=component.component_type,
        link_type=component.link_type,
        status=statuses.get(component.id, ComponentStatus.NORMAL),
        metadata=component.metadata,
    )


def _related(item: service.RelatedComponent) -> RelatedComponentResponse:
    component = item.component
    return RelatedComponentResponse(
        id=component.id,
        component_key=component.component_key,
        name=component.name,
        component_type=component.component_type,
        link_type=component.link_type,
        hops=item.hops,
    )
