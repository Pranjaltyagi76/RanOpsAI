"""Public responses must not reveal what was injected (context/architecture.md §3).

Phase 6 adds the investigation context to this check.
"""

import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.faults.templates import TEMPLATES
from tests.conftest import HeldJobRunner
from tests.test_simulations_api import URL, _component_id, _start

TARGETS = {
    "backhaul_degradation": "LINK-MH-02",
    "cell_congestion": "CELL-03",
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
        if not name.endswith("Request"):
            assert not HIDDEN_FIELDS & set(schema.get("properties", {})), name
