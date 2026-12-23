"""Scenario library (public part), simulation runs, and telemetry."""

import uuid
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ColumnElement,
    ForeignKey,
    Text,
    UniqueConstraint,
    func,
    or_,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, REAL
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import JobStatus
from app.db.base import Base
from app.models.columns import CreatedAt, Timestamp, UuidPk, one_of


class ScenarioDefinition(Base):
    """Public part only; the hidden part is in `evaluation.scenario_hidden`."""

    __tablename__ = "scenario_definitions"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    fault_type: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    severity_options: Mapped[list[str]] = mapped_column(JSONB)
    target_requirements: Mapped[dict[str, Any]] = mapped_column(JSONB)
    scenario_version: Mapped[int]


class SimulationRun(Base):
    """Stores nothing that reveals the injected fault: that lives in `evaluation`."""

    __tablename__ = "simulation_runs"
    __table_args__ = (
        one_of("status", JobStatus),
        one_of("detection_status", JobStatus),
    )

    id: Mapped[UuidPk]
    topology_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topologies.id"), index=True)
    label: Mapped[str] = mapped_column(Text)
    is_mystery: Mapped[bool] = mapped_column(default=False)
    is_showcase: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(Text, default=JobStatus.QUEUED.value)
    stage: Mapped[str | None] = mapped_column(Text)
    random_seed: Mapped[int] = mapped_column(BigInteger)
    simulator_version: Mapped[str] = mapped_column(Text)
    run_parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    started_at: Mapped[Timestamp | None]
    completed_at: Mapped[Timestamp | None]
    # NULL means the run never expires (showcase runs).
    expires_at: Mapped[Timestamp | None] = mapped_column(index=True)
    # Latest detection job; NULL means detection was never started.
    detection_status: Mapped[str | None] = mapped_column(Text)
    detected_at: Mapped[Timestamp | None]
    # Versions and settings, kept even when nothing was detected.
    detector_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    @classmethod
    def not_expired(cls) -> ColumnElement[bool]:
        """Expired runs are hidden at once, even if they are deleted only later."""
        return or_(cls.expires_at.is_(None), cls.expires_at > func.now())


class TelemetrySeries(Base):
    """One row per series, not per point: about 40x smaller (ADR-02). NULL elements are gaps."""

    __tablename__ = "telemetry_series"
    __table_args__ = (
        UniqueConstraint("run_id", "component_id", "metric_name"),
        CheckConstraint("interval_seconds > 0", name="interval_positive"),
    )

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id", ondelete="CASCADE"))
    component_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("network_components.id"))
    metric_name: Mapped[str] = mapped_column(Text)
    start_at: Mapped[Timestamp]
    interval_seconds: Mapped[int]
    values: Mapped[list[float | None]] = mapped_column(ARRAY(REAL))
