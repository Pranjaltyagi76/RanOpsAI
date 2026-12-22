"""Read-only topology endpoints. Topologies are created only by the seed script."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_session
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
from app.services.topology import service

router = APIRouter(tags=["topology"])

DbSession = Annotated[Session, Depends(get_session)]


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
def get_topology_graph(topology_id: uuid.UUID, session: DbSession) -> TopologyGraphResponse:
    loaded = service.get_topology(session, topology_id)
    return TopologyGraphResponse(
        topology=TopologySummaryResponse.model_validate(loaded.summary),
        nodes=[ComponentResponse.model_validate(c) for c in loaded.components.values()],
        edges=[EdgeResponse.model_validate(edge) for edge in loaded.edges],
    )


@router.get("/components/{component_id}", response_model=ComponentDetailResponse)
def get_component(component_id: uuid.UUID, session: DbSession) -> ComponentDetailResponse:
    detail = service.get_component(session, component_id)
    component = ComponentResponse.model_validate(detail.component)
    return ComponentDetailResponse(
        **component.model_dump(),
        topology_id=detail.topology.id,
        topology_key=detail.topology.key,
        upstream=[_related(item) for item in detail.upstream],
        downstream=[_related(item) for item in detail.downstream],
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
