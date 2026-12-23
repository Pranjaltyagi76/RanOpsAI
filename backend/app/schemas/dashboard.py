"""Dashboard API contract."""

from pydantic import BaseModel

from app.schemas.incident import IncidentResponse
from app.schemas.simulation import RunResponse


class NetworkHealthResponse(BaseModel):
    """Averages over the whole newest completed run."""

    run: RunResponse
    availability_pct: float | None
    latency_ms: float | None  # as the user groups see it
    packet_loss_pct: float | None


class DashboardResponse(BaseModel):
    simulations: int
    unresolved_incidents: int
    anomalies: int
    network: NetworkHealthResponse | None  # None: no run has completed yet
    latest_runs: list[RunResponse]
    severe_incidents: list[IncidentResponse]  # unresolved ones of high or critical severity
