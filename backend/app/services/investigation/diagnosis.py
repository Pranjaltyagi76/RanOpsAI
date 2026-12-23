"""The structured result of an investigation (context/system_design.md §6.4)."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

Score = Annotated[float, Field(ge=0, le=1)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Evidence(_Strict):
    component_key: str
    metric: str
    metric_label: str
    unit: str
    at: datetime  # simulated time of the observed value
    observed_value: float | None  # a stored telemetry value; None: nothing was reported
    baseline_value: float  # median before the incident
    observation: str


class CheckResult(_Strict):
    check_id: str
    expects: str
    satisfied: bool
    detail: str


class Hypothesis(_Strict):
    hypothesis: str
    title: str
    summary: str
    runbook_version: int
    root_component: str | None
    score: Score  # share of its confirmation checks that are satisfied
    checks: list[CheckResult]


class RecommendedCheck(_Strict):
    check_id: str
    text: str


class Confidence(_Strict):
    """Parts of the evidence score; not a probability."""

    coverage: Score
    margin: Score
    completeness: Score
    abstain_threshold: Score


class Diagnosis(_Strict):
    incident_id: str
    headline: str
    primary_hypothesis: str
    root_component: str | None
    affected_components: list[str]  # nearest to the core first
    topology_finding: str
    evidence: list[Evidence]
    # Best supported first, then explanations that could not be tested.
    alternative_hypotheses: list[str]
    recommended_checks: list[RecommendedCheck]
    hypotheses: list[Hypothesis] = Field(min_length=1)  # all that were tested, best first
    confidence: Score
    confidence_parts: Confidence
    abstained: bool
    abstain_reason: str | None
    provider: str
    is_fallback: bool
    agent_version: str

    @model_validator(mode="after")
    def _is_consistent(self) -> "Diagnosis":
        if self.primary_hypothesis != self.hypotheses[0].hypothesis:
            raise ValueError("the primary hypothesis must be the best one")
        if self.primary_hypothesis in self.alternative_hypotheses:
            raise ValueError("the primary hypothesis is no alternative to itself")
        if self.abstained != (self.abstain_reason is not None):
            raise ValueError("abstaining needs a reason, and only abstaining does")
        return self
