"""Benchmark API contract."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.core.enums import FaultSeverity, JobStatus
from app.schemas.detection import DetectionStartRequest
from app.schemas.evaluation import RunScoreResponse


class _FromService(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SuiteResponse(BaseModel):
    name: str
    cases: int
    scenario_ids: list[str]
    topology_keys: list[str]
    seeds: list[int]


class SuiteListResponse(BaseModel):
    items: list[SuiteResponse]


class BenchmarkStartRequest(DetectionStartRequest):
    """A suite, and the settings of the statistical detector to run it with."""

    suite: str


class SummaryResponse(BaseModel):
    """None means there was nothing to judge, for example no fault runs."""

    cases: int
    fault_cases: int
    missed_faults: int
    true_positives: int
    false_positives: int
    detection_precision: float | None
    detection_recall: float | None
    detection_f1: float | None
    false_positives_per_100_series_hours: float | None
    median_delay_points: float | None
    p90_delay_points: float | None
    detections_per_run: float
    root_cause_top1: float | None
    root_cause_top3: float | None
    root_component_hit: float | None
    component_jaccard: float | None
    evidence_precision: float | None
    evidence_recall: float | None
    check_relevance: float | None
    abstain_rate: float | None
    incidents: int
    incidents_right: int
    false_alarms: int
    false_alarms_dismissed: int
    incidents_per_fault_run: float | None
    incidents_per_normal_run: float | None
    policy_compliance: float | None


class BenchmarkResponse(BaseModel):
    id: uuid.UUID
    name: str
    suite: str
    status: JobStatus
    error: str | None
    is_baseline: bool
    is_showcase: bool
    completed_cases: int
    total_cases: int
    created_at: datetime
    completed_at: datetime | None
    # None until the benchmark has completed.
    summary: SummaryResponse | None


class BenchmarkCaseResponse(BaseModel):
    scenario_id: str
    topology_key: str
    target_component_key: str
    severity: FaultSeverity
    seed: int
    scores: RunScoreResponse


class BenchmarkDetailResponse(BenchmarkResponse):
    # Versions, settings, seeds, and matching rules: enough to repeat it.
    configuration: dict[str, Any]
    scenarios: dict[str, SummaryResponse]
    cases: list[BenchmarkCaseResponse]


class MetricChangeResponse(_FromService):
    metric: str
    label: str
    kind: Literal["share", "rate", "points"]
    higher_is_better: bool
    before: float | None
    after: float | None
    has_rule: bool  # whether a change for the worse can count as a regression
    regression: bool


class ComparisonResponse(BaseModel):
    benchmark: BenchmarkResponse
    against: BenchmarkResponse
    # False: other cases or scoring rules, so no regressions are judged.
    comparable: bool
    changes: list[MetricChangeResponse]
