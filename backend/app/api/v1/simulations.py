"""Simulation runs and their telemetry."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from pydantic import AwareDatetime

from app.api.deps import AppSettings, DbSession, Jobs
from app.core.rate_limit import SIMULATION_LIMIT, limiter
from app.schemas.common import Limit, Offset, Page
from app.schemas.simulation import (
    RunResponse,
    RunStatusResponse,
    SeriesResponse,
    SimulationCreateRequest,
    TelemetryResponse,
)
from app.services.detection import service as detection
from app.services.simulation import runs, telemetry

router = APIRouter(prefix="/simulations", tags=["simulations"])


@router.post("", response_model=RunResponse, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(SIMULATION_LIMIT)
def start_simulation(
    request: Request,
    body: SimulationCreateRequest,
    session: DbSession,
    settings: AppSettings,
    jobs: Jobs,
) -> RunResponse:
    row = runs.start_run(
        session,
        jobs,
        settings,
        topology_id=body.topology_id,
        points=body.points,
        seed=body.seed,
        scenario=runs.ScenarioRequest(
            scenario_id=body.scenario.id,
            target_component_id=body.scenario.target_component_id,
            severity=body.scenario.severity,
            duration_points=body.scenario.duration_points,
        )
        if body.scenario
        else None,
        mystery=body.mystery,
    )
    return _run_response(row)


@router.get("", response_model=Page[RunResponse])
def list_simulations(session: DbSession, limit: Limit = 20, offset: Offset = 0) -> Page:
    rows, total = runs.list_runs(session, limit=limit, offset=offset)
    items = [_run_response(row) for row in rows]
    return Page[RunResponse](items=items, total=total, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=RunResponse)
def get_simulation(run_id: uuid.UUID, session: DbSession) -> RunResponse:
    return _run_response(runs.get_run(session, run_id))


@router.get("/{run_id}/status", response_model=RunStatusResponse)
def get_simulation_status(run_id: uuid.UUID, session: DbSession) -> RunStatusResponse:
    run, _ = runs.get_run(session, run_id)
    return RunStatusResponse(
        id=run.id,
        status=run.status,
        stage=run.stage,
        error=run.error,
        detection_status=run.detection_status,
    )


@router.get("/{run_id}/telemetry", response_model=TelemetryResponse)
def get_simulation_telemetry(
    run_id: uuid.UUID,
    session: DbSession,
    component_id: uuid.UUID,
    metric: str | None = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    max_points: Annotated[int, Query(ge=10, le=1000)] = 500,
    include_range: bool = False,
    include_bounds: bool = False,
) -> TelemetryResponse:
    run, _ = runs.get_run(session, run_id)
    result = telemetry.read(
        session,
        run,
        component_id=component_id,
        metric=metric,
        start=start,
        end=end,
        max_points=max_points,
        bounds=detection.normal_range(run) if include_bounds else None,
    )
    return TelemetryResponse(
        run_id=run.id,
        component_id=result.component.id,
        component_key=result.component.component_key,
        component_type=result.component.component_type,
        interval_seconds=result.interval_seconds,
        series=[_series_response(item, include_range) for item in result.series],
    )


def _run_response(row: runs.RunRow) -> RunResponse:
    run, topology = row
    return RunResponse(
        id=run.id,
        status=run.status,
        stage=run.stage,
        error=run.error,
        detection_status=run.detection_status,
        label=run.label,
        topology_id=topology.id,
        topology_key=topology.key,
        topology_name=topology.name,
        is_mystery=run.is_mystery,
        is_showcase=run.is_showcase,
        points=run.run_parameters["points"],
        interval_seconds=run.run_parameters["interval_seconds"],
        random_seed=run.random_seed,
        simulator_version=run.simulator_version,
        created_at=run.created_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
        expires_at=run.expires_at,
        detected_at=run.detected_at,
    )


def _series_response(item: telemetry.SeriesSlice, include_range: bool) -> SeriesResponse:
    values = [_compact(value) for value in item.values]
    value_range = [
        (_compact(low), _compact(high))
        for low, high in zip(item.minimums, item.maximums, strict=True)
    ]
    bounds = None
    if item.lows is not None or item.highs is not None:
        nothing = [None] * len(values)
        bounds = [
            (_compact(low), _compact(high))
            for low, high in zip(item.lows or nothing, item.highs or nothing, strict=True)
        ]
    return SeriesResponse(
        metric=item.metric.name,
        label=item.metric.label,
        unit=item.metric.unit,
        downsampled=item.downsampled,
        points=list(zip(item.timestamps, values, strict=True)),
        range=value_range if include_range else None,
        bounds=bounds,
    )


def _compact(value: float | None) -> float | None:
    """Six significant digits: all that float32 storage holds, without its rounding noise."""
    return None if value is None else float(f"{value:.6g}")
