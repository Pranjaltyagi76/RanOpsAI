"""Start-up recovery: free instances sleep and restart, which kills in-flight jobs."""

import logging

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.enums import JobStatus
from app.db.session import DatabaseNotConfiguredError, new_session
from app.models.public import BenchmarkRun, SimulationRun
from app.services.simulation.runs import delete_expired_runs

logger = logging.getLogger(__name__)

INTERRUPTED = "Interrupted by server restart."
_UNFINISHED = (JobStatus.QUEUED.value, JobStatus.RUNNING.value)


def recover(session: Session) -> None:
    """Fail unfinished jobs and delete expired visitor runs."""
    runs = session.execute(
        update(SimulationRun)
        .where(SimulationRun.status.in_(_UNFINISHED))
        .values(status=JobStatus.FAILED.value, stage=None, error=INTERRUPTED)
    ).rowcount
    detections = session.execute(
        update(SimulationRun)
        .where(SimulationRun.detection_status.in_(_UNFINISHED))
        .values(detection_status=JobStatus.FAILED.value, stage=None)
    ).rowcount
    benchmarks = session.execute(
        update(BenchmarkRun)
        .where(BenchmarkRun.status.in_(_UNFINISHED))
        .values(status=JobStatus.FAILED.value, error=INTERRUPTED)
    ).rowcount
    expired = delete_expired_runs(session)
    session.commit()
    logger.info(
        "start-up recovery",
        extra={
            "runs_failed": runs,
            "detections_failed": detections,
            "benchmarks_failed": benchmarks,
            "runs_expired": expired,
        },
    )


def recover_on_startup() -> None:
    """Never blocks start-up: the app must still serve `/health` without a database."""
    try:
        with new_session() as session:
            recover(session)
    except DatabaseNotConfiguredError:
        logger.info("start-up recovery skipped: database not configured")
    except SQLAlchemyError as exc:
        logger.error("start-up recovery failed", extra={"reason": type(exc).__name__})
