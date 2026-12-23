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
from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE, BadDirection

CATALOG = Path(__file__).parent / "catalog"
NO_FAULT = "no_fault"

# The only symptom tag of a runbook that fits a change of any single metric.
ANY = "any"

Change = Literal["up", "down", "missing"]
Symptom = tuple[ComponentType, str, Change]
CheckId = Annotated[str, StringConstraints(pattern=r"^[a-z]+\.[a-z_]+$")]


_PLACES = {
    "users": ComponentType.UE_GROUP,
    "cells": ComponentType.CELL,
    "units": ComponentType.RU,
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MetricRule(_Strict):
    """Met when a metric changed like this at the suspected component, or for most around it."""

    # root: the suspected component. users: the user groups below it. cells and units: the cells
    # and Radio Units on a path through it.
    at: Literal["root", "users", "cells", "units"]
    metric: str
    change: Literal["up", "down", "steady"]
    # And its typical value reached this level.
    at_least: float | None = None
    at_most: float | None = None
    # Also met when the component stopped reporting.
    or_silent: bool = False


class IncidentRule(_Strict):
    """Met when the incident as a whole has this property."""

    incident: Literal[
        "short_lived", "no_lasting_change", "users_unaffected", "single_metric", "gradual"
    ]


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
    # Where the cause would be; None if it can be anywhere, or if nothing is broken.
    component_type: ComponentType | None = None
    symptom_tags: tuple[str, ...] = ()
    # Where symptoms show besides the cause and everything below it.
    reaches: tuple[Literal["upstream", "neighbour_cells"], ...] = ()
    confirmation_checks: tuple[ConfirmationCheck, ...] = Field(min_length=1)
    # Other explanations worth ruling out, whether or not they have a runbook yet.
    alternatives: tuple[str, ...] = ()
    safe_next_checks: tuple[NextCheck, ...] = Field(min_length=1)
    summary: str

    @property
    def symptoms(self) -> tuple[Symptom, ...]:
        if self.fits_any_metric:
            return _all_symptoms()
        parts = (tag.split(":") for tag in self.symptom_tags)
        return tuple((ComponentType(type_), metric, change) for type_, metric, change in parts)

    @property
    def fits_any_metric(self) -> bool:
        return self.symptom_tags == (ANY,)

    @model_validator(mode="after")
    def _is_consistent(self) -> "Runbook":
        for component_type, metric, change in self.symptoms:
            if metric not in METRICS_BY_COMPONENT_TYPE[component_type] or change not in (
                "up",
                "down",
                "missing",
            ):
                raise ValueError(f"unknown symptom {component_type}:{metric}:{change}")
        for check in self.confirmation_checks:
            if isinstance(check.rule, MetricRule) and check.rule.change != "steady":
                at = _PLACES.get(check.rule.at, self.component_type)
                # A confirmed check must also show up as evidence, which is picked by symptom.
                if (at, check.rule.metric, check.rule.change) not in self.symptoms:
                    raise ValueError(f"{check.id} is not among the symptoms")
        return self


def _all_symptoms() -> tuple[Symptom, ...]:
    return tuple(
        (component_type, metric, change)
        for component_type, metrics in METRICS_BY_COMPONENT_TYPE.items()
        for metric in metrics
        for change in ("up", "down")
        if METRICS[metric].bad_direction in (change, BadDirection.BOTH)
    )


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
