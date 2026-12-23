import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import FaultSeverity
from app.models.evaluation import RunFaultConfig, ScenarioGroundTruth, ScenarioHidden
from app.models.public import SimulationRun, TelemetrySeries
from app.services.faults.injector import FaultConfig, inject
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.simulation import runs
from app.services.simulation.generator import generate_normal
from tests.conftest import HeldJobRunner
from tests.test_generator import MEDIUM
from tests.test_simulations_api import URL, _component_id, _start, _topology_id


def _scenario(db: Session, scenario_id: str, target: str, **options) -> dict:
    return {"id": scenario_id, "target_component_id": _component_id(db, target), **options}


def _error(client: TestClient, db: Session, scenario: dict, **body) -> tuple[int, str]:
    response = client.post(
        URL, json={"topology_id": _topology_id(db), "scenario": scenario, **body}
    )
    return response.status_code, response.json()["error"]["code"]


def test_library_lists_all_scenarios_with_their_public_part(db_client: TestClient) -> None:
    items = db_client.get("/api/v1/scenarios").json()["items"]

    assert len(items) == 10
    assert items[0] == {
        "id": "backhaul_degradation",
        "name": "Backhaul degradation",
        "description": items[0]["description"],
        "severity_options": ["low", "medium", "high"],
        "target_component_types": ["transport_link"],
        "target_link_types": ["backhaul", "midhaul"],
    }
    outage = next(item for item in items if item["id"] == "cell_outage")
    assert outage["severity_options"] == ["high"]


def test_scenario_run_stores_faulty_telemetry_and_the_hidden_truth(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    scenario = _scenario(
        db, "backhaul_degradation", "LINK-MH-01", severity="high", duration_points=90
    )
    run = _start(db_client, db, seed=10_001, scenario=scenario)
    jobs.run_all()

    run_id = uuid.UUID(run["id"])
    config = db.get(RunFaultConfig, run_id)
    assert (config.scenario_id, config.target_component_key) == (
        "backhaul_degradation",
        "LINK-MH-01",
    )
    assert (config.severity, config.fault_start, config.fault_end) == ("high", 180, 270)
    truth = db.scalars(
        select(ScenarioGroundTruth).where(ScenarioGroundTruth.run_id == run_id)
    ).one()
    assert truth.root_cause == "transport_link_degradation"
    assert truth.affected_component_keys == ["LINK-MH-01", "UEG-01", "UEG-02"]
    assert truth.expected_checks

    fault = FaultConfig("backhaul_degradation", "LINK-MH-01", FaultSeverity.HIGH, 180, 270)
    expected = inject(generate_normal(MEDIUM, 10_001, 360), MEDIUM, fault, 10_001).telemetry
    stored = db.scalar(
        select(TelemetrySeries.values).where(
            TelemetrySeries.run_id == run_id,
            TelemetrySeries.component_id == uuid.UUID(_component_id(db, "LINK-MH-01")),
            TelemetrySeries.metric_name == "latency_ms",
        )
    )
    assert np.array(stored, np.float32).tobytes() == expected["LINK-MH-01", "latency_ms"].tobytes()


def test_normal_runs_have_no_hidden_rows(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    _start(db_client, db)
    jobs.run_all()

    assert db.scalar(select(func.count()).select_from(RunFaultConfig)) == 0
    assert db.scalar(select(func.count()).select_from(ScenarioGroundTruth)) == 0


def test_failed_scenario_run_keeps_no_hidden_rows(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, monkeypatch
) -> None:
    def explode(*_args):
        raise RuntimeError

    monkeypatch.setattr(runs.telemetry, "store", explode)
    run = _start(db_client, db, scenario=_scenario(db, "cell_congestion", "CELL-01"))
    jobs.run_all()

    assert db_client.get(f"{URL}/{run['id']}/status").json()["status"] == "failed"
    assert db.scalar(select(func.count()).select_from(RunFaultConfig)) == 0


def test_hidden_rows_are_deleted_with_the_run(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run = _start(db_client, db, scenario=_scenario(db, "cell_congestion", "CELL-01"))
    jobs.run_all()

    db.delete(db.get(SimulationRun, uuid.UUID(run["id"])))
    db.commit()

    assert db.scalar(select(func.count()).select_from(RunFaultConfig)) == 0
    assert db.scalar(select(func.count()).select_from(ScenarioGroundTruth)) == 0


def test_impossible_scenarios_are_rejected(db_client: TestClient, db: Session) -> None:
    link = _scenario(db, "backhaul_degradation", "LINK-BH-01")

    assert _error(db_client, db, link | {"id": "nope"}) == (404, "scenario_not_found")
    outage = _scenario(db, "cell_outage", "CELL-01", severity="low")
    assert _error(db_client, db, outage) == (422, "severity_not_available")
    for target in ("LINK-FH-01", "CELL-01"):
        scenario = _scenario(db, "backhaul_degradation", target)
        assert _error(db_client, db, scenario) == (422, "target_not_eligible")
    unknown = link | {"target_component_id": str(uuid.uuid4())}
    assert _error(db_client, db, unknown) == (404, "component_not_found")
    assert _error(db_client, db, link | {"duration_points": 61}, points=240) == (
        422,
        "fault_window_too_long",
    )
    assert db.scalar(select(func.count()).select_from(SimulationRun)) == 0


@pytest.mark.parametrize(
    "option", [{"severity": "extreme"}, {"duration_points": 9}, {"duration_points": 181}]
)
def test_invalid_scenario_options_are_rejected(
    db_client: TestClient, db: Session, option: dict
) -> None:
    scenario = _scenario(db, "cell_congestion", "CELL-01", **option)

    assert _error(db_client, db, scenario) == (422, "validation_error")


def test_an_omitted_severity_is_one_the_scenario_has(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    for scenario, severity in (("cell_outage", "high"), ("cell_congestion", "medium")):
        run = _start(db_client, db, scenario=_scenario(db, scenario, "CELL-01"))
        jobs.run_all()
        assert db.get(RunFaultConfig, uuid.UUID(run["id"])).severity == severity


def test_a_mystery_hides_every_choice_and_reveals_it_with_the_scores(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    runs_ = [db_client.post(URL, json={"mystery": True}).json() for _ in range(6)]
    jobs.run_all()

    choices = set()
    for run in runs_:
        assert (run["label"], run["is_mystery"]) == ("Mystery incident", True)
        assert (run["topology_key"], run["points"]) == ("demo-medium", 360)
        assert run["random_seed"] >= 10_000
        hidden = db.get(RunFaultConfig, uuid.UUID(run["id"]))
        choices.add((hidden.scenario_id, hidden.target_component_key, hidden.severity))
        body = db_client.get(f"{URL}/{run['id']}").json()
        assert body["status"] == "completed"
        assert hidden.scenario_id not in str(body) and hidden.target_component_key not in str(body)
    assert len(choices) > 1

    run_url = f"{URL}/{runs_[0]['id']}"
    assert db_client.get(f"{run_url}/evaluation").status_code == 404
    db_client.post(f"{run_url}/detect")
    jobs.run_all()
    incidents = db_client.get(f"/api/v1/incidents?run_id={runs_[0]['id']}").json()["items"]
    for incident in incidents:
        db_client.post(f"/api/v1/incidents/{incident['id']}/investigate", json={})
    truth = db_client.post(f"{run_url}/evaluate").json()["truth"]
    hidden = db.get(RunFaultConfig, uuid.UUID(runs_[0]["id"]))
    assert (truth["scenario_id"], truth["target_component_key"], truth["severity"]) == (
        hidden.scenario_id,
        hidden.target_component_key,
        hidden.severity,
    )


def test_the_seed_of_a_mystery_does_not_give_its_choice_away(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, monkeypatch
) -> None:
    monkeypatch.setattr(runs, "_random_seed", lambda: 10_001)
    for _ in range(8):
        db_client.post(URL, json={"mystery": True})
    jobs.run_all()

    hidden = db.scalars(select(RunFaultConfig)).all()
    assert len({(h.scenario_id, h.target_component_key, h.severity) for h in hidden}) > 1


def test_a_mystery_leaves_nothing_to_choose(db_client: TestClient, db: Session) -> None:
    topology = {"topology_id": _topology_id(db, "demo-small")}
    accepted = db_client.post(URL, json={"mystery": True, "points": 240, **topology})
    assert (accepted.status_code, accepted.json()["topology_key"]) == (202, "demo-small")

    for extra in ({"seed": 10_001}, {"scenario": _scenario(db, "cell_congestion", "CELL-01")}):
        assert db_client.post(URL, json={"mystery": True, **extra}).status_code == 422
    assert db_client.post(URL, json={}).status_code == 422


def test_seeding_stores_the_hidden_part_of_every_scenario(db: Session) -> None:
    rows = {row.scenario_id: row for row in db.scalars(select(ScenarioHidden))}

    assert set(rows) == set(SCENARIOS_BY_ID)
    assert rows["cell_congestion"].root_cause == "cell_congestion"
    assert rows["backhaul_degradation"].expected_symptoms[0] == {
        "component": "target",
        "metric": "latency_ms",
        "direction": "up",
    }
