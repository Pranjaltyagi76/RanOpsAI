"""Public scenario library."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.public import ScenarioDefinition
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.faults.templates import TEMPLATES


@dataclass(frozen=True)
class ScenarioView:
    definition: ScenarioDefinition
    available: bool  # whether it can be simulated yet


def list_scenarios(session: Session) -> list[ScenarioView]:
    """In catalogue order. There are only ever a handful, so there are no pages."""
    order = list(SCENARIOS_BY_ID)
    rows = session.scalars(select(ScenarioDefinition).where(ScenarioDefinition.id.in_(order)))
    return [
        ScenarioView(row, available=row.id in TEMPLATES)
        for row in sorted(rows, key=lambda row: order.index(row.id))
    ]
