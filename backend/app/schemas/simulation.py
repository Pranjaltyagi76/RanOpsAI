"""Simulation API contract. Nothing here may reveal an injected fault."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import ComponentType, FaultSeverity, JobStatus
from app.core.seeds import VISITOR_SEEDS
from app.services.simulation.runs import (
    DEFAULT_FAULT_POINTS,
    DEFAULT_POINTS,
    MAX_FAULT_POINTS,
    MIN_FAULT_POINTS,
    MIN_POINTS,
)


class ScenarioInjectionRequest(BaseModel):
    """Write-only: what was injected is never returned before the run is evaluated."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Scenario id from `GET /scenarios`.")
    target_component_id: uuid.UUID
    severity: FaultSeverity | None = Field(
        default=None, description="Omitted: medium, or the only one the scenario has."
    )
    duration_points: int = Field(
        default=DEFAULT_FAULT_POINTS, ge=MIN_FAULT_POINTS, le=MAX_FAULT_POINTS
    )


class SimulationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topology_id: uuid.UUID | None = Field(
        default=None, description="May be omitted for a mystery only."
    )
    points: int = Field(
        default=DEFAULT_POINTS,
        ge=MIN_POINTS,
        description="Run length in points of one simulated minute.",
    )
    seed: int | None = Field(
        default=None,
        ge=VISITOR_SEEDS.start,
        lt=VISITOR_SEEDS.stop,
        description="Same topology, scenario, and seed give identical data. Random if omitted.",
    )
    scenario: ScenarioInjectionRequest | None = Field(
        default=None, description="Omitted: normal operation."
    )
    mystery: bool = Field(
        default=False, description="The server picks scenario, target, severity, and seed."
    )

    @model_validator(mode="after")
    def _is_unambiguous(self) -> "SimulationCreateRequest":
        if self.mystery and (self.scenario or self.seed is not None):
            raise ValueError("a mystery picks its scenario and seed itself")
        if self.topology_id is None and not self.mystery:
            raise ValueError("topology_id is required")
        return self


class RunStatusResponse(BaseModel):
    id: uuid.UUID
    status: JobStatus
    stage: str | None
    error: str | None
    # None: detection was never started.
    detection_status: JobStatus | None


class RunResponse(RunStatusResponse):
    label: str
    topology_id: uuid.UUID
    topology_key: str
    topology_name: str
    is_mystery: bool
    is_showcase: bool
    points: int
    interval_seconds: int
    random_seed: int
    simulator_version: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None
    detected_at: datetime | None


class SeriesResponse(BaseModel):
    metric: str
    label: str
    unit: str
    downsampled: bool
    points: list[tuple[datetime, float | None]]
    # Minimum and maximum per point, only with `include_range=true`.
    range: list[tuple[float | None, float | None]] | None
    # Lowest and highest normal value per point, only with `include_bounds=true`.
    # A side is null when the detector does not watch it, or has too little history.
    bounds: list[tuple[float | None, float | None]] | None


class TelemetryResponse(BaseModel):
    run_id: uuid.UUID
    component_id: uuid.UUID
    component_key: str
    component_type: ComponentType
    interval_seconds: int
    series: list[SeriesResponse]
