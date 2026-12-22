"""Hidden tables in the `evaluation` schema: per-run fault configuration and ground truth.

Only `app.services.evaluation` may import this package (context/architecture.md §3).
"""

import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import FaultSeverity
from app.db.base import Base
from app.models.columns import UuidPk, one_of

SCHEMA = "evaluation"

__all__ = ["SCHEMA", "RunFaultConfig", "ScenarioGroundTruth", "ScenarioHidden"]


class RunFaultConfig(Base):
    __tablename__ = "run_fault_configs"
    __table_args__ = (
        one_of("severity", FaultSeverity),
        CheckConstraint("fault_end > fault_start", name="window_order"),
        {"schema": SCHEMA},
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenario_definitions.id"))
    target_component_key: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(Text)
    # Point indices, half-open: [fault_start, fault_end).
    fault_start: Mapped[int]
    fault_end: Mapped[int]
    injection_parameters: Mapped[dict[str, Any]] = mapped_column(JSONB)


class ScenarioHidden(Base):
    __tablename__ = "scenario_hidden"
    __table_args__ = ({"schema": SCHEMA},)

    scenario_id: Mapped[str] = mapped_column(
        ForeignKey("scenario_definitions.id", ondelete="CASCADE"), primary_key=True
    )
    injection_template: Mapped[dict[str, Any]] = mapped_column(JSONB)
    root_cause: Mapped[str] = mapped_column(Text)
    expected_symptoms: Mapped[list[Any]] = mapped_column(JSONB)
    expected_checks: Mapped[list[str]] = mapped_column(JSONB)


class ScenarioGroundTruth(Base):
    __tablename__ = "scenario_ground_truth"
    __table_args__ = ({"schema": SCHEMA},)

    id: Mapped[UuidPk]
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("simulation_runs.id", ondelete="CASCADE"), unique=True
    )
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenario_definitions.id"))
    root_cause: Mapped[str] = mapped_column(Text)
    affected_component_keys: Mapped[list[str]] = mapped_column(JSONB)
    expected_symptoms: Mapped[list[Any]] = mapped_column(JSONB)
    expected_checks: Mapped[list[str]] = mapped_column(JSONB)
