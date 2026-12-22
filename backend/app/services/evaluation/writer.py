"""Write-only port to the hidden tables (context/architecture.md §3).

The simulator records the truth through these functions. Nothing here reads it back.
"""

import uuid
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.evaluation import RunFaultConfig, ScenarioGroundTruth, ScenarioHidden
from app.services.faults.injector import FaultConfig, GroundTruth
from app.services.faults.templates import FaultTemplate


def record_scenario(session: Session, scenario_id: str, template: FaultTemplate) -> None:
    """Insert or update the hidden part of a scenario definition."""
    values = {
        "injection_template": template.injection_template(),
        "root_cause": template.root_cause,
        "expected_symptoms": template.expected_symptoms(),
        "expected_checks": list(template.expected_checks),
    }
    session.execute(
        insert(ScenarioHidden)
        .values(scenario_id=scenario_id, **values)
        .on_conflict_do_update(index_elements=["scenario_id"], set_=values)
    )


def record_run_fault(
    session: Session, run_id: uuid.UUID, fault: FaultConfig, parameters: dict[str, Any]
) -> None:
    session.add(
        RunFaultConfig(
            run_id=run_id,
            scenario_id=fault.scenario_id,
            target_component_key=fault.target_key,
            severity=fault.severity.value,
            fault_start=fault.start,
            fault_end=fault.end,
            injection_parameters=parameters,
        )
    )


def record_ground_truth(
    session: Session, run_id: uuid.UUID, scenario_id: str, truth: GroundTruth
) -> None:
    session.add(
        ScenarioGroundTruth(
            run_id=run_id,
            scenario_id=scenario_id,
            root_cause=truth.root_cause,
            affected_component_keys=list(truth.affected_components),
            expected_symptoms=list(truth.symptoms),
            expected_checks=list(truth.expected_checks),
        )
    )
