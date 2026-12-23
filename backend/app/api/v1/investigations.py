"""Investigations of incidents, and the runbooks they consult."""

import uuid

from fastapi import APIRouter

from app.api.deps import AppSettings, DbSession
from app.models.public import Investigation, Runbook
from app.schemas.investigation import (
    InvestigateRequest,
    InvestigationResponse,
    RunbookListResponse,
    RunbookResponse,
)
from app.services.investigation import service
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.runbooks import service as runbooks

router = APIRouter(tags=["investigations"])


@router.post("/incidents/{incident_id}/investigate", response_model=InvestigationResponse)
def investigate(
    incident_id: uuid.UUID, body: InvestigateRequest, session: DbSession, settings: AppSettings
) -> InvestigationResponse:
    """Runs at once: rules over stored data take well under a second."""
    return _response(
        service.investigate(
            session, incident_id, DemoInvestigationProvider(), settings.abstain_threshold
        )
    )


@router.get("/incidents/{incident_id}/investigation", response_model=InvestigationResponse)
def get_investigation(incident_id: uuid.UUID, session: DbSession) -> InvestigationResponse:
    return _response(service.get_latest(session, incident_id))


@router.get("/runbooks", response_model=RunbookListResponse)
def list_runbooks(session: DbSession) -> RunbookListResponse:
    return RunbookListResponse(items=[_runbook(r) for r in runbooks.list_runbooks(session)])


@router.get("/runbooks/{runbook_id}", response_model=RunbookResponse)
def get_runbook(runbook_id: uuid.UUID, session: DbSession) -> RunbookResponse:
    return _runbook(runbooks.get_runbook(session, runbook_id))


def _response(investigation: Investigation) -> InvestigationResponse:
    return InvestigationResponse(
        id=investigation.id,
        incident_id=investigation.incident_id,
        created_at=investigation.created_at,
        diagnosis=investigation.diagnosis,
    )


def _runbook(runbook: Runbook) -> RunbookResponse:
    return RunbookResponse(
        id=runbook.id,
        fault_type=runbook.fault_type,
        title=runbook.title,
        version=runbook.version,
        content=runbook.content,
        updated_at=runbook.updated_at,
    )
