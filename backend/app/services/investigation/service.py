"""Runs investigations of stored incidents and keeps their results."""

import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.models.public import Incident, Investigation, SimulationRun
from app.services.investigation import context
from app.services.investigation.providers import InvestigationProvider

logger = logging.getLogger(__name__)


def investigate(
    session: Session,
    incident_id: uuid.UUID,
    provider: InvestigationProvider,
    abstain_threshold: float,
) -> Investigation:
    """Investigate once per agent version and provider; asking again returns the same result."""
    is_showcase = _require_incident(session, incident_id)
    stored = select(Investigation).where(
        Investigation.incident_id == incident_id,
        Investigation.agent_version == provider.agent_version,
        Investigation.provider == provider.name,
    )
    existing = session.scalar(stored)
    if existing is not None:
        return existing
    if is_showcase:
        raise AppError(
            "The showcase cannot be changed.", code="showcase_read_only", status_code=409
        )

    # Here and not at the top: LangGraph would slow down every start of the backend.
    from app.services.investigation.graph import investigate as run_workflow

    started = time.perf_counter()
    state = run_workflow(lambda: context.load(session, incident_id), provider, abstain_threshold)
    diagnosis = state["diagnosis"]
    try:
        session.execute(
            insert(Investigation)
            .values(
                incident_id=incident_id,
                agent_version=diagnosis.agent_version,
                provider=diagnosis.provider,
                is_fallback=diagnosis.is_fallback,
                diagnosis=diagnosis.model_dump(mode="json"),
                confidence=diagnosis.confidence,
                abstained=diagnosis.abstained,
            )
            # Somebody else asked at the same moment and was faster.
            .on_conflict_do_nothing()
        )
        session.commit()
    except IntegrityError as error:
        # Detection ran again meanwhile and replaced the incident.
        session.rollback()
        raise _incident_not_found() from error
    logger.info(
        "investigation finished",
        extra={
            "incident_id": str(incident_id),
            "provider": provider.name,
            "abstained": diagnosis.abstained,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )
    return session.scalars(stored).one()


def get_latest(session: Session, incident_id: uuid.UUID) -> Investigation:
    _require_incident(session, incident_id)
    latest = session.scalar(
        select(Investigation)
        .where(Investigation.incident_id == incident_id)
        .order_by(Investigation.created_at.desc())
        .limit(1)
    )
    if latest is None:
        raise NotFoundError(
            "This incident has not been investigated yet.", code="investigation_not_found"
        )
    return latest


def _require_incident(session: Session, incident_id: uuid.UUID) -> bool:
    """Whether the incident belongs to the read-only showcase."""
    is_showcase = session.scalar(
        select(SimulationRun.is_showcase)
        .join(Incident, Incident.run_id == SimulationRun.id)
        .where(Incident.id == incident_id, SimulationRun.not_expired())
    )
    if is_showcase is None:
        raise _incident_not_found()
    return is_showcase


def _incident_not_found() -> NotFoundError:
    return NotFoundError("Incident not found. Its run may have expired.", code="incident_not_found")
