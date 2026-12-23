"""Incidents: list, detail, and status."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.api.deps import DbSession
from app.core.enums import IncidentSeverity, IncidentStatus
from app.schemas.common import Limit, Offset, Page
from app.schemas.incident import (
    AffectedComponentResponse,
    IncidentDetailResponse,
    IncidentResponse,
    IncidentUpdateRequest,
    InvestigationSummary,
)
from app.services.incidents import service

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=Page[IncidentResponse])
def list_incidents(
    session: DbSession,
    run_id: uuid.UUID | None = None,
    severity: IncidentSeverity | None = None,
    status: IncidentStatus | None = None,
    component_key: str | None = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Page[IncidentResponse]:
    wanted = service.IncidentFilter(
        run_id=run_id,
        severities=(severity,) if severity else (),
        statuses=(status,) if status else (),
        component_key=component_key,
        start=start,
        end=end,
    )
    views, total = service.list_incidents(session, wanted, limit=limit, offset=offset)
    items = [IncidentResponse(**incident_fields(view)) for view in views]
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/{incident_id}", response_model=IncidentDetailResponse)
def get_incident(incident_id: uuid.UUID, session: DbSession) -> IncidentDetailResponse:
    return _detail(session, service.get_incident(session, incident_id))


@router.patch("/{incident_id}", response_model=IncidentDetailResponse)
def update_incident(
    incident_id: uuid.UUID, body: IncidentUpdateRequest, session: DbSession
) -> IncidentDetailResponse:
    return _detail(session, service.set_status(session, incident_id, body.status))


def incident_fields(view: service.IncidentView) -> dict:
    incident = view.incident
    return {
        "id": incident.id,
        "display_id": service.display_id(incident.number),
        "run_id": view.run.id,
        "run_created_at": view.run.created_at,
        "topology_id": view.topology.id,
        "topology_name": view.topology.name,
        "title": incident.title,
        "summary": incident.summary,
        "severity": incident.severity,
        "status": incident.status,
        "started_at": incident.started_at,
        "ended_at": incident.ended_at,
        "component_keys": [c.component_key for c in view.components],
        "detection_count": view.detection_count,
        "investigation": view.investigation
        and InvestigationSummary(
            headline=view.investigation.diagnosis["headline"],
            confidence=view.investigation.confidence,
            abstained=view.investigation.abstained,
        ),
    }


def _detail(session: DbSession, view: service.IncidentView) -> IncidentDetailResponse:
    # Showcase incidents never change.
    allowed = () if view.run.is_showcase else service.TRANSITIONS[view.incident.status]
    return IncidentDetailResponse(
        **incident_fields(view),
        allowed_statuses=[status for status in IncidentStatus if status in allowed],
        components=[
            AffectedComponentResponse(
                id=item.component.id,
                component_key=item.component.component_key,
                name=item.component.name,
                component_type=item.component.component_type,
                link_type=item.component.link_type,
                severity=item.severity,
                detection_count=item.detection_count,
                started_at=item.started_at,
                ended_at=item.ended_at,
            )
            for item in service.affected_components(session, view)
        ],
    )
