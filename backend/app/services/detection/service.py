"""Detection job of a run: start, execute, read results."""

import logging
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from functools import partial

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.core.enums import JobStatus
from app.core.errors import AppError
from app.models.public import DetectionResult, Incident, NetworkComponent, SimulationRun
from app.services.detection import iforest, stat
from app.services.detection.engine import DetectorConfig, detect
from app.services.detection.types import Detection
from app.services.incidents import service as incidents
from app.services.jobs.runner import JobRunner
from app.services.simulation import telemetry
from app.services.topology import service as topology_service

logger = logging.getLogger(__name__)

# With the number of the incident it belongs to.
DetectionRow = tuple[DetectionResult, NetworkComponent, int | None]

_ACTIVE = (JobStatus.QUEUED.value, JobStatus.RUNNING.value)


def start_detection(
    session: Session, jobs: JobRunner, run: SimulationRun, config: DetectorConfig
) -> None:
    """Queue detection. Running it again replaces the earlier detections and incidents."""
    if run.is_showcase:
        raise AppError(
            "The showcase cannot be changed.", code="showcase_read_only", status_code=409
        )
    if run.status != JobStatus.COMPLETED:
        raise AppError("This run has no telemetry yet.", code="run_not_completed", status_code=409)
    # One conditional update, so that two requests at once cannot both start a job.
    claimed = session.execute(
        update(SimulationRun)
        .where(
            SimulationRun.id == run.id,
            or_(
                SimulationRun.detection_status.is_(None),
                SimulationRun.detection_status.not_in(_ACTIVE),
            ),
        )
        .values(detection_status=JobStatus.QUEUED.value)
    ).rowcount
    if not claimed:
        raise AppError(
            "Detection is already running for this run.",
            code="detection_in_progress",
            status_code=409,
        )
    session.commit()
    session.refresh(run)
    jobs.submit(execute_detection, run.id, config)


def execute_detection(session: Session, run_id: uuid.UUID, config: DetectorConfig) -> None:
    """Job: run all detectors over a run's stored telemetry and group what they find.

    Detections and incidents are replaced together, or not at all.
    """
    run = session.get(SimulationRun, run_id)
    if run is None or run.detection_status != JobStatus.QUEUED:
        return
    run.detection_status = JobStatus.RUNNING.value
    run.stage = "detecting"
    session.commit()

    started = time.perf_counter()
    count = 0
    try:
        topology = topology_service.get_topology(session, run.topology_id)
        ids = {c.component_key: c.id for c in topology.components.values()}
        types = {c.component_key: c.component_type for c in topology.components.values()}
        detections = detect(telemetry.load(session, run, topology), types, config)
        count = len(detections)
        run.stage = "grouping"
        session.commit()

        session.execute(delete(DetectionResult).where(DetectionResult.run_id == run_id))
        assigned = incidents.replace_incidents(session, run, topology, detections)
        if assigned:
            session.execute(
                insert(DetectionResult),
                [_row(run_id, incident_id, ids[d.component_key], d) for incident_id, d in assigned],
            )
        settings = config.describe()
        settings[iforest.NAME]["training_data_hash"] = iforest.trained_models(
            config.iforest
        ).training_data_hash
        run.detector_config = settings
        run.detected_at = datetime.now(UTC)
        run.detection_status = JobStatus.COMPLETED.value
    except Exception:
        logger.exception("detection failed", extra={"run_id": str(run_id)})
        session.rollback()
        run.detection_status = JobStatus.FAILED.value
    run.stage = None
    session.commit()
    logger.info(
        "detection finished",
        extra={
            "run_id": str(run_id),
            "status": run.detection_status,
            "detections": count,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )


def _row(
    run_id: uuid.UUID, incident_id: uuid.UUID, component_id: uuid.UUID, detection: Detection
) -> dict:
    return {
        "run_id": run_id,
        "incident_id": incident_id,
        "component_id": component_id,
        "metric_name": detection.metric,
        "detector_name": detection.detector,
        "detector_version": detection.detector_version,
        "window_start": detection.start,
        "window_end": detection.end,
        "anomaly_score": detection.score,
        "is_anomaly": True,
        "evidence": {
            "observed": detection.observed,
            "baseline": detection.baseline,
            "threshold": detection.threshold,
            "severity": detection.severity.value,
            "explanation": detection.explanation,
            "features": [asdict(feature) for feature in detection.features],
        },
    }


def list_detections(
    session: Session,
    run: SimulationRun,
    *,
    component_id: uuid.UUID | None,
    incident_id: uuid.UUID | None,
    detector: str | None,
    limit: int,
    offset: int,
) -> tuple[list[DetectionRow], int]:
    """Results of the last completed detection, ordered by time."""
    if run.detection_status != JobStatus.COMPLETED:
        raise AppError(
            "Detection has not finished for this run.",
            code="detection_not_completed",
            status_code=409,
        )
    conditions = [DetectionResult.run_id == run.id]
    if component_id is not None:
        conditions.append(DetectionResult.component_id == component_id)
    if incident_id is not None:
        conditions.append(DetectionResult.incident_id == incident_id)
    if detector is not None:
        conditions.append(DetectionResult.detector_name == detector)

    total = session.scalar(select(func.count()).select_from(DetectionResult).where(*conditions))
    rows = session.execute(
        select(DetectionResult, NetworkComponent, Incident.number)
        .join(NetworkComponent, NetworkComponent.id == DetectionResult.component_id)
        .outerjoin(Incident, Incident.id == DetectionResult.incident_id)
        .where(*conditions)
        .order_by(
            DetectionResult.window_start,
            NetworkComponent.component_key,
            DetectionResult.metric_name,
            DetectionResult.detector_name,
            DetectionResult.id,
        )
        .limit(limit)
        .offset(offset)
    )
    return [(detection, component, number) for detection, component, number in rows], total or 0


def normal_range(run: SimulationRun) -> telemetry.Bounds:
    """The range the statistical detector accepts, with the settings last used on this run."""
    settings = (run.detector_config or {}).get(stat.NAME, {})
    config = stat.StatConfig(**{k: v for k, v in settings.items() if k != "version"})
    return partial(stat.bounds, config=config)
