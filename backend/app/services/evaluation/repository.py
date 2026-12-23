"""The only code that reads the hidden `evaluation` schema (context/architecture.md §3)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import FaultSeverity
from app.models.evaluation import RunFaultConfig, ScenarioGroundTruth
from app.services.faults.injector import FaultConfig, GroundTruth


def load_truth(session: Session, run_id: uuid.UUID) -> tuple[FaultConfig, GroundTruth] | None:
    """What was injected into a run and what should be found; None if it was started without."""
    row = session.execute(
        select(RunFaultConfig, ScenarioGroundTruth)
        .join(ScenarioGroundTruth, ScenarioGroundTruth.run_id == RunFaultConfig.run_id)
        .where(RunFaultConfig.run_id == run_id)
    ).one_or_none()
    if row is None:
        return None
    fault, truth = row
    return (
        FaultConfig(
            scenario_id=fault.scenario_id,
            target_key=fault.target_component_key,
            severity=FaultSeverity(fault.severity),
            start=fault.fault_start,
            end=fault.fault_end,
        ),
        GroundTruth(
            root_cause=truth.root_cause,
            affected_components=tuple(truth.affected_component_keys),
            symptoms=tuple(truth.expected_symptoms),
            expected_checks=tuple(truth.expected_checks),
        ),
    )
