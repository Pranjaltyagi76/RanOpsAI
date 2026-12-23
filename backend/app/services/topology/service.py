"""Topology queries.

A topology never changes once seeded, so each one is loaded once per process and kept as plain
immutable data (never ORM objects, which belong to a session). The cache key includes the
version, so re-seeding a changed blueprint takes effect without a restart.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ComponentType, LinkType
from app.core.errors import NotFoundError
from app.models.public import NetworkComponent, Topology, TopologyEdge
from app.services.topology.graph import TopologyGraph


@dataclass(frozen=True)
class ComponentView:
    id: uuid.UUID
    component_key: str
    name: str
    component_type: ComponentType
    link_type: LinkType | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class EdgeView:
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID


@dataclass(frozen=True)
class RelatedComponent:
    component: ComponentView
    hops: int


@dataclass(frozen=True)
class TopologySummary:
    id: uuid.UUID
    key: str
    name: str
    description: str
    version: int
    created_at: datetime
    component_count: int


@dataclass(frozen=True)
class LoadedTopology:
    summary: TopologySummary
    components: dict[uuid.UUID, ComponentView]
    edges: tuple[EdgeView, ...]
    graph: TopologyGraph[uuid.UUID]
    key_graph: TopologyGraph[str]  # the same graph with component keys as nodes

    @property
    def component_counts(self) -> dict[ComponentType, int]:
        return dict(Counter(c.component_type for c in self.components.values()))


@dataclass(frozen=True)
class ComponentDetail:
    component: ComponentView
    topology: TopologySummary
    upstream: list[RelatedComponent]
    downstream: list[RelatedComponent]


_cache: dict[tuple[uuid.UUID, int], LoadedTopology] = {}


def clear_cache() -> None:
    _cache.clear()


def list_topologies(
    session: Session, *, limit: int, offset: int
) -> tuple[list[TopologySummary], int]:
    total = session.scalar(select(func.count()).select_from(Topology)) or 0
    component_count = (
        select(func.count())
        .where(NetworkComponent.topology_id == Topology.id)
        .correlate(Topology)
        .scalar_subquery()
    )
    rows = session.execute(
        select(Topology, component_count)
        .order_by(component_count, Topology.key)
        .limit(limit)
        .offset(offset)
    )
    return [_summary(topology, count) for topology, count in rows], total


def get_topology(session: Session, topology_id: uuid.UUID) -> LoadedTopology:
    topology = session.get(Topology, topology_id)
    if topology is None:
        raise NotFoundError("Topology not found.", code="topology_not_found")

    cache_key = (topology.id, topology.version)
    if cache_key not in _cache:
        _cache[cache_key] = _load(session, topology)
    return _cache[cache_key]


def get_component(session: Session, component_id: uuid.UUID) -> ComponentDetail:
    topology_id = session.scalar(
        select(NetworkComponent.topology_id).where(NetworkComponent.id == component_id)
    )
    if topology_id is None:
        raise NotFoundError("Component not found.", code="component_not_found")

    loaded = get_topology(session, topology_id)

    def related(distances: dict[uuid.UUID, int]) -> list[RelatedComponent]:
        items = [RelatedComponent(loaded.components[id_], hops) for id_, hops in distances.items()]
        return sorted(items, key=lambda item: (item.hops, item.component.component_key))

    return ComponentDetail(
        component=loaded.components[component_id],
        topology=loaded.summary,
        upstream=related(loaded.graph.upstream(component_id)),
        downstream=related(loaded.graph.downstream(component_id)),
    )


def _summary(topology: Topology, component_count: int) -> TopologySummary:
    return TopologySummary(
        id=topology.id,
        key=topology.key,
        name=topology.name,
        description=topology.description,
        version=topology.version,
        created_at=topology.created_at,
        component_count=component_count,
    )


def _load(session: Session, topology: Topology) -> LoadedTopology:
    components = {
        row.id: ComponentView(
            id=row.id,
            component_key=row.component_key,
            name=row.name,
            component_type=ComponentType(row.component_type),
            link_type=LinkType(row.link_type) if row.link_type else None,
            metadata=row.attributes,
        )
        for row in session.scalars(
            select(NetworkComponent)
            .where(NetworkComponent.topology_id == topology.id)
            .order_by(NetworkComponent.component_key)
        )
    }
    edges = tuple(
        EdgeView(row.id, row.source_component_id, row.target_component_id)
        for row in session.scalars(
            select(TopologyEdge).where(TopologyEdge.topology_id == topology.id)
        )
    )
    keys = {component.id: component.component_key for component in components.values()}
    return LoadedTopology(
        summary=_summary(topology, len(components)),
        components=components,
        edges=edges,
        graph=TopologyGraph(components, ((edge.source, edge.target) for edge in edges)),
        key_graph=TopologyGraph(
            keys.values(), ((keys[edge.source], keys[edge.target]) for edge in edges)
        ),
    )
