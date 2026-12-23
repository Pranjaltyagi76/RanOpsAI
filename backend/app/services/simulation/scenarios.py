"""Public scenario library."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.public import ScenarioDefinition
from app.services.faults.scenarios import SCENARIOS_BY_ID


def list_scenarios(session: Session) -> list[ScenarioDefinition]:
    """In catalogue order. There are only ever a handful, so there are no pages."""
    order = list(SCENARIOS_BY_ID)
    rows = session.scalars(select(ScenarioDefinition).where(ScenarioDefinition.id.in_(order)))
    return sorted(rows, key=lambda row: order.index(row.id))
