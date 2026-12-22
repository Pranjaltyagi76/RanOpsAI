"""Evaluation scores and benchmark results. Scores only: ground truth stays in `evaluation`."""

import uuid
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import JobStatus
from app.db.base import Base
from app.models.columns import CreatedAt, Timestamp, UuidPk, one_of


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), index=True
    )
    # NULL when a run produced no incident to investigate.
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE")
    )
    benchmark_version: Mapped[str | None] = mapped_column(Text)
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
    created_at: Mapped[CreatedAt]
    completed_at: Mapped[Timestamp | None]


class BenchmarkCaseResult(Base):
    __tablename__ = "benchmark_case_results"

    id: Mapped[UuidPk]
    benchmark_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), index=True
    )
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenario_definitions.id"))
    seed: Mapped[int] = mapped_column(BigInteger)
    detector_version: Mapped[str] = mapped_column(Text)
    agent_version: Mapped[str] = mapped_column(Text)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
