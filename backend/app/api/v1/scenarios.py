"""Public scenario library."""

from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.scenario import ScenarioListResponse, ScenarioResponse
from app.services.simulation import scenarios

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get("", response_model=ScenarioListResponse)
def list_scenarios(session: DbSession) -> ScenarioListResponse:
    return ScenarioListResponse(
        items=[_response(item) for item in scenarios.list_scenarios(session)]
    )


def _response(item: scenarios.ScenarioView) -> ScenarioResponse:
    definition = item.definition
    return ScenarioResponse(
        id=definition.id,
        name=definition.name,
        description=definition.description,
        severity_options=definition.severity_options,
        target_component_types=definition.target_requirements["component_types"],
        target_link_types=definition.target_requirements.get("link_types", []),
        available=item.available,
    )
