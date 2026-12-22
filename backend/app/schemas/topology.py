"""Topology API contract."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.enums import ComponentStatus, ComponentType, LinkType


class _FromAttributes(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TopologySummaryResponse(_FromAttributes):
    id: uuid.UUID
    key: str
    name: str
    description: str
    version: int
    created_at: datetime
    component_count: int


class TopologyDetailResponse(TopologySummaryResponse):
    component_counts: dict[ComponentType, int]


class ComponentResponse(_FromAttributes):
    id: uuid.UUID
    component_key: str
    name: str
    component_type: ComponentType
    link_type: LinkType | None
    status: ComponentStatus
    metadata: dict[str, Any]


class EdgeResponse(_FromAttributes):
    """Points downstream: from the component nearer the core to the one nearer the UEs."""

    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID


class TopologyGraphResponse(BaseModel):
    topology: TopologySummaryResponse
    nodes: list[ComponentResponse]
    edges: list[EdgeResponse]


class RelatedComponentResponse(BaseModel):
    id: uuid.UUID
    component_key: str
    name: str
    component_type: ComponentType
    link_type: LinkType | None
    hops: int


class ComponentDetailResponse(ComponentResponse):
    topology_id: uuid.UUID
    topology_key: str
    upstream: list[RelatedComponentResponse]
    downstream: list[RelatedComponentResponse]
