"""Public responses must not reveal what was injected (context/architecture.md §3).

The same goes for what an investigation is given to work with.
"""

import json
import re

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select, update
from sqlalchemy.orm import Session

from app.models.evaluation import RunFaultConfig, ScenarioGroundTruth
from app.models.public import Incident, SimulationRun
from app.services.faults.templates import TEMPLATES
from app.services.investigation import context
from app.services.investigation.graph import investigate
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.runbooks.catalogue import runbooks
from tests.conftest import HeldJobRunner
from tests.test_incidents_api import _detected
from tests.test_simulations_api import URL, _component_id, _start

TARGETS = {
    "backhaul_degradation": "LINK-MH-02",
    "cell_congestion": "CELL-03",
    "ru_failure": "RU-01",
    "handover_failure_spike": "CELL-02",
    "radio_interference": "CELL-04",
    "traffic_surge": "UEG-03",
    "du_saturation": "DU-01",
    "cell_outage": "CELL-01",
    "kpi_drift": "CORE-01",
    "normal_variation": "RU-02",
}
HIDDEN_FIELDS = {
    "scenario",
    "scenario_id",
    "fault_type",
    "root_cause",
    "target_component_key",
    "target_component_id",
    "fault_start",
    "fault_end",
    "injection_parameters",
    "injection_template",
    "affected_component_keys",
    "expected_symptoms",
    "expected_checks",
}
# Schemas that do name a scenario, and the only paths that may return them.
REVEALING = {
    "TruthResponse": {
        "/api/v1/simulations/{run_id}/evaluate",
        "/api/v1/simulations/{run_id}/evaluation",
    },
    # The cases of a suite are fixed and public; they are nobody's run.
    "BenchmarkCaseResponse": {"/api/v1/benchmarks/{benchmark_id}"},
}
# Differ between any two runs, whatever was injected.
PER_RUN_FIELDS = {"id", "created_at", "started_at", "completed_at", "expires_at"}


def test_runs_look_the_same_whatever_was_injected(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    assert set(TARGETS) == set(TEMPLATES), "add a target for the new scenario"
    seen = set()
    for scenario_id, target in TARGETS.items():
        scenario = {
            "id": scenario_id,
            "target_component_id": _component_id(db, target),
            "severity": "high",
            "duration_points": 77,
        }
        created = _start(db_client, db, seed=10_001, scenario=scenario)
        jobs.run_all()
        run_url = f"{URL}/{created['id']}"
        bodies = [created, *(db_client.get(url).json() for url in (run_url, f"{run_url}/status"))]
        bodies.append(
            next(r for r in db_client.get(URL).json()["items"] if r["id"] == created["id"])
        )

        text = json.dumps(bodies)
        assert TEMPLATES[scenario_id].root_cause not in text
        assert scenario_id not in text and target not in text
        seen.add(
            json.dumps(
                [{k: v for k, v in body.items() if k not in PER_RUN_FIELDS} for body in bodies]
            )
        )

    # Also covers severity and duration: they are the same here, and declared nowhere below.
    assert len(seen) == 1


def test_no_public_response_declares_a_hidden_field(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    for name, schema in schemas.items():
        # Runbooks describe every known fault type and belong to no run.
        if not name.endswith(("Request", "RunbookResponse")) and name not in REVEALING:
            assert not HIDDEN_FIELDS & set(schema.get("properties", {})), name


def test_only_evaluations_and_benchmarks_reveal_a_scenario(client: TestClient) -> None:
    api = client.get("/openapi.json").json()

    def mentions(part, name: str, seen: frozenset[str] = frozenset()) -> bool:
        """Whether a response contains this schema, directly or inside another one."""
        found = set(re.findall(r"#/components/schemas/(\w+)", json.dumps(part))) - seen
        return name in found or any(
            mentions(api["components"]["schemas"][other], name, seen | found) for other in found
        )

    for schema, expected in REVEALING.items():
        paths = {
            path
            for path, methods in api["paths"].items()
            if any(mentions(method["responses"], schema) for method in methods.values())
        }
        assert paths == expected, schema


def test_investigations_never_see_what_was_injected(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    statements: list[str] = []

    def record(_conn, _cursor, statement: str, *_rest) -> None:
        statements.append(statement)

    for scenario_id, target in TARGETS.items():
        # The harmless variation raises a false alarm with this seed.
        seed = 10_077 if scenario_id == "normal_variation" else 10_001
        run_id = _detected(db_client, db, jobs, scenario_id, target, seed=seed)
        incidents = db.scalars(select(Incident.id).where(Incident.run_id == run_id)).all()
        assert incidents
        for incident_id in incidents:
            before = context.load(db, incident_id).model_dump_json()
            truth = TEMPLATES[scenario_id]
            # Quoted: `handover_failure` is also the beginning of a metric name.
            assert f'"{truth.root_cause}"' not in before and scenario_id not in before
            assert not any(f'"{field}"' in before for field in HIDDEN_FIELDS)
            assert "Scenario run" not in before

            event.listen(db.get_bind(), "before_cursor_execute", record)
            state = investigate(
                lambda incident_id=incident_id: context.load(db, incident_id),
                DemoInvestigationProvider(),
                0.5,
            )
            event.remove(db.get_bind(), "before_cursor_execute", record)

            # Runbooks name every fault type, but always the same ones: they cannot tell which.
            assert all(r is runbooks()[r.fault_type] for r in state["retrieved"])

            # The same incident of a run about which nothing true is stored gives the same result.
            db.execute(delete(ScenarioGroundTruth))
            db.execute(delete(RunFaultConfig))
            db.execute(update(SimulationRun).values(label="Something else"))
            assert context.load(db, incident_id).model_dump_json() == before

    read = "\n".join(statements)
    assert "telemetry_series" in read
    assert "evaluation." not in read and "scenario" not in read and ".label" not in read
