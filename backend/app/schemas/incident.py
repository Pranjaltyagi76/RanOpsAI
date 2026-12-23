"""Incident API contract."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core.enums import ComponentType, IncidentSeverity, IncidentStatus, LinkType


class IncidentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus


class InvestigationSummary(BaseModel):
    headline: str
    confidence: float  # evidence score, not a probability
    abstained: bool


class IncidentResponse(BaseModel):
    id: uuid.UUID
    display_id: str  # counts from INC-0001 within its run
    run_id: uuid.UUID
    run_created_at: datetime
    topology_id: uuid.UUID
    topology_name: str
    title: str
    summary: str
    severity: IncidentSeverity
    status: IncidentStatus
    # Simulated time of the first and last anomalous point.
    started_at: datetime
    ended_at: datetime
    # Nearest to the core first.
    component_keys: list[str]
    detection_count: int
    investigation: InvestigationSummary | None  # None: not investigated yet


class AffectedComponentResponse(BaseModel):
    id: uuid.UUID
    component_key: str
    name: str
    component_type: ComponentType
    link_type: LinkType | None
    severity: IncidentSeverity
    detection_count: int
    started_at: datetime
    ended_at: datetime


class IncidentDetailResponse(IncidentResponse):
    allowed_statuses: list[IncidentStatus]  # what the status can be changed to now
    components: list[AffectedComponentResponse]
