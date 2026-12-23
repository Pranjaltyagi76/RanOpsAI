"""Evaluation scores and benchmark results. Scores only: ground truth stays in `evaluation`."""

import uuid
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import FaultSeverity, JobStatus
from app.db.base import Base
from app.models.columns import CreatedAt, Timestamp, UuidPk, one_of


class EvaluationResult(Base):
    """One per run. It is out of date once `detected_at` differs from the run's."""

    __tablename__ = "evaluation_results"

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), unique=True
    )
    # The diagnosis the run is judged by; NULL when no incident belongs to a fault.
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE")
    )
    scoring_version: Mapped[str] = mapped_column(Text)
    # The detection these scores are about: detecting again replaces what was scored.
    detected_at: Mapped[Timestamp]
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = (one_of("status", JobStatus),)

    id: Mapped[UuidPk]
    name: Mapped[str] = mapped_column(Text)
    scenario_suite_version: Mapped[str] = mapped_column(Text)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, default=JobStatus.QUEUED.value)
    aggregate_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_showcase: Mapped[bool] = mapped_column(default=False)
    # The reference other benchmarks of its suite are compared with; the newest one counts.
    is_baseline: Mapped[bool] = mapped_column(default=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    completed_at: Mapped[Timestamp | None]


class BenchmarkCaseResult(Base):
    __tablename__ = "benchmark_case_results"
    __table_args__ = (
        UniqueConstraint("benchmark_id", "scenario_id", "topology_key", "seed"),
        one_of("severity", FaultSeverity),
    )

    id: Mapped[UuidPk]
    benchmark_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE")
    )
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenario_definitions.id"))
    topology_key: Mapped[str] = mapped_column(Text)
    target_component_key: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(BigInteger)
    detector_version: Mapped[str] = mapped_column(Text)
    agent_version: Mapped[str] = mapped_column(Text)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
