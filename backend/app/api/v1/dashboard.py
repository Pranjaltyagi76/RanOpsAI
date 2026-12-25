"""Everything the start page shows, in one request."""

from fastapi import APIRouter

from app.api.deps import DbSession
from app.api.v1.incidents import incident_fields
from app.api.v1.simulations import run_response
from app.schemas.dashboard import DashboardResponse, NetworkHealthResponse, ShowcaseResponse
from app.schemas.incident import IncidentResponse
from app.services.dashboard import service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(session: DbSession) -> DashboardResponse:
    overview = service.get_overview(session)
    network = overview.network
    showcase = overview.showcase
    return DashboardResponse(
        simulations=overview.simulations,
        unresolved_incidents=overview.unresolved_incidents,
        anomalies=overview.anomalies,
        network=network
        and NetworkHealthResponse(
            run=run_response(network.run),
            availability_pct=network.availability_pct,
            latency_ms=network.latency_ms,
            packet_loss_pct=network.packet_loss_pct,
        ),
        latest_runs=[run_response(row) for row in overview.latest_runs],
        severe_incidents=[
            IncidentResponse(**incident_fields(view)) for view in overview.severe_incidents
        ],
        showcase=showcase
        and ShowcaseResponse(
            run=run_response(showcase.run),
            incident=showcase.incident and IncidentResponse(**incident_fields(showcase.incident)),
            benchmark_id=showcase.benchmark_id,
        ),
    )
