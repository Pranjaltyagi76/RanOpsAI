"""Scenario library contract: the public part only (context/system_design.md §4.3)."""

from pydantic import BaseModel

from app.core.enums import ComponentType, FaultSeverity, LinkType


class ScenarioResponse(BaseModel):
    id: str
    name: str
    description: str
    severity_options: list[FaultSeverity]
    target_component_types: list[ComponentType]
    # Empty: any link type will do.
    target_link_types: list[LinkType]
    available: bool


class ScenarioListResponse(BaseModel):
    items: list[ScenarioResponse]
