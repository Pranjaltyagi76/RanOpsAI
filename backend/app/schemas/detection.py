"""Detection API contract."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ComponentType, IncidentSeverity
from app.services.detection.stat import StatConfig


class DetectorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    label: str
    description: str
    version: str
    parameters: dict[str, Any]


class DetectorListResponse(BaseModel):
    items: list[DetectorResponse]


class DetectionStartRequest(BaseModel):
    """Settings of the statistical detector for this run only."""

    model_config = ConfigDict(extra="forbid")

    threshold: float = Field(
        default=StatConfig.threshold,
        ge=2,
        le=20,
        description="Distance from the recent median, in robust standard deviations.",
    )
    persistence: int = Field(
        default=StatConfig.persistence, ge=1, le=30, description="Consecutive points needed."
    )


class FeatureResponse(BaseModel):
    metric: str
    label: str
    unit: str
    observed: float
    baseline: float
    deviation: float


class DetectionResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID | None
    incident_display_id: str | None
    component_id: uuid.UUID
    component_key: str
    component_type: ComponentType
    metric: str  # "multivariate" when a detector judges all metrics together
    metric_label: str
    unit: str | None
    detector: str
    detector_version: str
    # First and last anomalous point.
    started_at: datetime
    ended_at: datetime
    duration_points: int
    score: float
    threshold: float
    severity: IncidentSeverity
    observed: float | None
    baseline: float | None
    explanation: str
    features: list[FeatureResponse]
