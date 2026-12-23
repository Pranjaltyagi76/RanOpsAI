"""Evaluation API contract: the only response that reveals what was injected into a run."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core.enums import FaultSeverity


class _FromService(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TruthResponse(_FromService):
    root_cause: str
    affected_component_keys: list[str]
    # None when the run was started without a scenario.
    scenario_id: str | None
    scenario_name: str | None
    target_component_key: str | None
    severity: FaultSeverity | None
    started_at: datetime | None
    ended_at: datetime | None


class DetectionScoreResponse(_FromService):
    is_fault: bool
    true_positives: int
    false_positives: int
    delay_points: int | None  # None: no fault, or nobody noticed it
    series_hours: float


class DiagnosisScoreResponse(_FromService):
    """About the main incident. The first three are None if its diagnosis abstained."""

    root_cause_top1: bool | None
    root_cause_top3: bool | None
    root_component_hit: bool | None
    component_jaccard: float
    evidence_precision: float | None
    evidence_recall: float
    check_relevance: float | None


class IncidentScoreResponse(_FromService):
    incident_id: str  # as shown to people: INC-0001
    # main: the run is judged by it. related: caused by the same fault. Otherwise: false_alarm.
    role: str
    outcome: str  # right, wrong, or unsure
    hypothesis: str | None
    root_component: str | None
    policy: dict[str, bool]


class RunScoreResponse(_FromService):
    detection: DetectionScoreResponse
    diagnosis: DiagnosisScoreResponse | None  # None: there was no fault to find
    abstained: bool
    incidents: list[IncidentScoreResponse]


class EvaluationResponse(_FromService):
    run_id: uuid.UUID
    created_at: datetime
    scoring_version: str
    truth: TruthResponse
    scores: RunScoreResponse
