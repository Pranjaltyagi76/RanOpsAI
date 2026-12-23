"""Detectors, detection jobs, and their results."""

import uuid
from typing import Literal

from fastapi import APIRouter, Request, status

from app.api.deps import DbSession, Jobs
from app.core.metrics import METRICS
from app.core.rate_limit import DETECTION_LIMIT, limiter
from app.models.public import SimulationRun
from app.schemas.common import Limit, Offset, Page
from app.schemas.detection import (
    DetectionResponse,
    DetectionStartRequest,
    DetectorListResponse,
    DetectorResponse,
    FeatureResponse,
)
from app.schemas.simulation import RunStatusResponse
from app.services.detection import service
from app.services.detection.catalogue import list_detectors
from app.services.detection.engine import DetectorConfig
from app.services.detection.stat import StatConfig
from app.services.incidents.service import display_id
from app.services.simulation import runs, telemetry

router = APIRouter(tags=["detection"])


@router.get("/detectors", response_model=DetectorListResponse)
def get_detectors() -> DetectorListResponse:
    return DetectorListResponse(
        items=[DetectorResponse.model_validate(detector) for detector in list_detectors()]
    )


@router.post(
    "/simulations/{run_id}/detect",
    response_model=RunStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(DETECTION_LIMIT)
def start_detection(
    request: Request,
    run_id: uuid.UUID,
    session: DbSession,
    jobs: Jobs,
    body: DetectionStartRequest | None = None,
) -> RunStatusResponse:
    body = body or DetectionStartRequest()
    run, _ = runs.get_run(session, run_id)
    config = DetectorConfig(stat=StatConfig(threshold=body.threshold, persistence=body.persistence))
    service.start_detection(session, jobs, run, config)
    return RunStatusResponse(
        id=run.id,
        status=run.status,
        stage=run.stage,
        error=run.error,
        detection_status=run.detection_status,
    )


@router.get("/simulations/{run_id}/detections", response_model=Page[DetectionResponse])
def list_detections(
    run_id: uuid.UUID,
    session: DbSession,
    component_id: uuid.UUID | None = None,
    incident_id: uuid.UUID | None = None,
    detector: Literal["stat", "iforest", "gap", "drift"] | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Page[DetectionResponse]:
    run, _ = runs.get_run(session, run_id)
    rows, total = service.list_detections(
        session,
        run,
        component_id=component_id,
        incident_id=incident_id,
        detector=detector,
        limit=limit,
        offset=offset,
    )
    items = [_response(run, row) for row in rows]
    return Page(items=items, total=total, limit=limit, offset=offset)


def _response(run: SimulationRun, row: service.DetectionRow) -> DetectionResponse:
    detection, component, incident_number = row
    evidence = detection.evidence
    metric = METRICS.get(detection.metric_name)  # None for multivariate detections
    return DetectionResponse(
        id=detection.id,
        incident_id=detection.incident_id,
        incident_display_id=display_id(incident_number) if incident_number else None,
        component_id=component.id,
        component_key=component.component_key,
        component_type=component.component_type,
        metric=detection.metric_name,
        metric_label=metric.label if metric else "All metrics together",
        unit=metric.unit if metric else None,
        detector=detection.detector_name,
        detector_version=detection.detector_version,
        started_at=telemetry.time_at(run, detection.window_start),
        ended_at=telemetry.time_at(run, detection.window_end),
        duration_points=detection.window_end - detection.window_start + 1,
        score=detection.anomaly_score,
        threshold=evidence["threshold"],
        severity=evidence["severity"],
        observed=evidence["observed"],
        baseline=evidence["baseline"],
        explanation=evidence["explanation"],
        features=[
            FeatureResponse(
                label=METRICS[feature["metric"]].label,
                unit=METRICS[feature["metric"]].unit,
                **feature,
            )
            for feature in evidence["features"]
        ],
    )
