"""Detections and the incidents they are grouped into."""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import IncidentSeverity, IncidentStatus
from app.db.base import Base
from app.models.columns import Timestamp, UuidPk, one_of


class DetectionResult(Base):
    __tablename__ = "detection_results"
    __table_args__ = (
        Index(None, "run_id", "component_id"),
        CheckConstraint("window_end >= window_start", name="window_order"),
    )

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id", ondelete="CASCADE"))
    # NULL only for results older than incidents.
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    component_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("network_components.id"))
    metric_name: Mapped[str] = mapped_column(Text)
    detector_name: Mapped[str] = mapped_column(Text)
    detector_version: Mapped[str] = mapped_column(Text)
    # Point indices into the run's series; the API derives timestamps.
    window_start: Mapped[int]
    window_end: Mapped[int]
    anomaly_score: Mapped[float] = mapped_column(Float)
    is_anomaly: Mapped[bool]
    # Observed value, baseline, threshold, severity, and explanation.
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("run_id", "number"),
        Index(None, "severity", "status"),
        one_of("severity", IncidentSeverity),
        one_of("status", IncidentStatus),
    )

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id", ondelete="CASCADE"))
    # Counts from 1 within a run; shown as INC-0001.
    number: Mapped[int]
    title: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, default=IncidentStatus.OPEN.value)
    started_at: Mapped[Timestamp]
    ended_at: Mapped[Timestamp | None]
    component_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    summary: Mapped[str | None] = mapped_column(Text)
