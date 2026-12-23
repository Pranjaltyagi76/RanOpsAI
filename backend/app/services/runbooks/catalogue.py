"""The runbook catalogue: Markdown files with YAML front matter (context/system_design.md §6.5).

Investigations use these files, not the database copies, so that a runbook always belongs to the
agent version that ships with it.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.enums import ComponentType
from app.core.metrics import METRICS_BY_COMPONENT_TYPE

CATALOG = Path(__file__).parent / "catalog"
NO_FAULT = "no_fault"

Change = Literal["up", "down"]
Symptom = tuple[ComponentType, str, Change]
CheckId = Annotated[str, StringConstraints(pattern=r"^[a-z]+\.[a-z_]+$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MetricRule(_Strict):
    """Met when a metric changed on the suspected component, or for most user groups below it."""

    at: Literal["root", "users"]
    metric: str
    change: Change
    at_least: float | None = None  # and its typical value reached this level


class IncidentRule(_Strict):
    """Met when the incident as a whole has this property."""

    incident: Literal["short_lived", "no_lasting_change", "users_unaffected"]


class ConfirmationCheck(_Strict):
    id: CheckId
    expects: str
    rule: MetricRule | IncidentRule


class NextCheck(_Strict):
    """Something safe for a person to look at. Never an action or a command."""

    id: CheckId
    text: str


class Runbook(_Strict):
    fault_type: str
    version: int
    title: str
    # Where the cause would be; None if nothing is broken.
    component_type: ComponentType | None = None
    symptom_tags: tuple[str, ...] = ()
    confirmation_checks: tuple[ConfirmationCheck, ...] = Field(min_length=1)
    # Other explanations worth ruling out, whether or not they have a runbook yet.
    alternatives: tuple[str, ...] = ()
    safe_next_checks: tuple[NextCheck, ...] = Field(min_length=1)
    summary: str

    @property
    def symptoms(self) -> tuple[Symptom, ...]:
        parts = (tag.split(":") for tag in self.symptom_tags)
        return tuple((ComponentType(type_), metric, change) for type_, metric, change in parts)

    @model_validator(mode="after")
    def _is_consistent(self) -> "Runbook":
        for component_type, metric, change in self.symptoms:
            if metric not in METRICS_BY_COMPONENT_TYPE[component_type] or change not in (
                "up",
                "down",
            ):
                raise ValueError(f"unknown symptom {component_type}:{metric}:{change}")
        for check in self.confirmation_checks:
            if isinstance(check.rule, MetricRule):
                at = self.component_type if check.rule.at == "root" else ComponentType.UE_GROUP
                # A confirmed check must also show up as evidence, which is picked by symptom.
                if (at, check.rule.metric, check.rule.change) not in self.symptoms:
                    raise ValueError(f"{check.id} is not among the symptoms")
        return self


def parse(content: str) -> Runbook:
    _, front_matter, body = content.split("---\n", 2)
    return Runbook(**yaml.safe_load(front_matter), summary=" ".join(body.split()))


@lru_cache
def contents() -> dict[str, str]:
    """Raw file per fault type."""
    files = sorted(CATALOG.glob("*.md"))
    return {path.stem: path.read_text(encoding="utf-8") for path in files}


@lru_cache
def runbooks() -> dict[str, Runbook]:
    return {fault_type: parse(content) for fault_type, content in contents().items()}
