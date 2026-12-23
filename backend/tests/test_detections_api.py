import json
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.versions import IFOREST_VERSION, STAT_VERSION
from app.models.public import DetectionResult, SimulationRun
from app.services.detection import service
from app.services.detection.engine import detect
from app.services.detection.stat import StatConfig, bounds
from app.services.faults.templates import TEMPLATES
from app.services.jobs.recovery import recover
from app.services.simulation.generator import generate_normal
from tests.conftest import HeldJobRunner
from tests.test_generator import MEDIUM
from tests.test_simulations_api import URL, _component_id, _start


@pytest.fixture
def faulty(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> str:
    """Id of a completed run with a slow and lossy backhaul link."""
    scenario = {
        "id": "backhaul_degradation",
        "target_component_id": _component_id(db, "LINK-BH-01"),
    }
    run = _start(db_client, db, seed=10_001, scenario=scenario)
    jobs.run_all()
    return run["id"]


def _detect(client: TestClient, jobs: HeldJobRunner, run_id: str, **body) -> None:
    response = client.post(f"{URL}/{run_id}/detect", json=body)
    assert response.status_code == 202, response.text
    assert response.json()["detection_status"] == "queued"
    jobs.run_all()


def _list(client: TestClient, run_id: str, **params) -> dict:
    response = client.get(f"{URL}/{run_id}/detections", params={"limit": 100, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_detectors_are_listed_with_version_and_settings(client: TestClient) -> None:
    items = {d["name"]: d for d in client.get("/api/v1/detectors").json()["items"]}

    assert set(items) == {"stat", "iforest", "gap", "drift"}
    assert items["stat"]["version"] == STAT_VERSION
    assert items["stat"]["parameters"]["threshold"] == 4
    assert items["iforest"]["parameters"]["training_seeds"] == [1000, 1019]


def test_detection_finds_the_fault_and_stores_its_evidence(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, faulty: str
) -> None:
    _detect(db_client, jobs, faulty)

    run = db_client.get(f"{URL}/{faulty}").json()
    assert (run["status"], run["detection_status"], run["stage"]) == (
        "completed",
        "completed",
        None,
    )
    assert run["detected_at"]
    config = db.get(SimulationRun, uuid.UUID(faulty)).detector_config
    assert config["iforest"]["version"] == IFOREST_VERSION
    assert config["iforest"]["training_data_hash"]

    page = _list(db_client, faulty, component_id=_component_id(db, "LINK-BH-01"), detector="stat")
    latency = next(d for d in page["items"] if d["metric"] == "latency_ms")
    assert latency["started_at"] == "2026-01-01T03:00:00Z"
    assert latency["severity"] == "high"
    assert latency["observed"] > 80 > latency["baseline"]
    assert latency["score"] > latency["threshold"] == 4
    assert (latency["unit"], latency["component_type"]) == ("ms", "transport_link")

    page = _list(db_client, faulty, detector="iforest")
    assert page["items"][0]["metric"] == "multivariate"
    assert len(page["items"][0]["features"]) == 3
    assert page["items"][0]["observed"] is None


def test_stored_detections_equal_detections_in_memory(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    """Benchmarks detect in memory: that must give what the app stores."""
    run = _start(db_client, db, seed=10_003, points=720)
    jobs.run_all()
    _detect(db_client, jobs, run["id"], threshold=2.5)
    components = {c.key: c.component_type for c in MEDIUM.components}
    config = service.DetectorConfig(stat=StatConfig(threshold=2.5))

    expected = detect(generate_normal(MEDIUM, 10_003, 720), components, config)

    items = _list(db_client, run["id"])["items"]
    assert expected
    assert [(d["component_key"], d["metric"], d["detector"], d["score"]) for d in items] == [
        (d.component_key, d.metric, d.detector, d.score) for d in expected[:100]
    ]


def test_detection_text_does_not_name_the_scenario(
    db_client: TestClient, jobs: HeldJobRunner, faulty: str
) -> None:
    _detect(db_client, jobs, faulty)

    text = json.dumps(_list(db_client, faulty))

    assert "backhaul_degradation" not in text
    assert not any(template.root_cause in text for template in TEMPLATES.values())


def test_detecting_again_replaces_the_results(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, faulty: str
) -> None:
    _detect(db_client, jobs, faulty)
    first = _list(db_client, faulty)
    _detect(db_client, jobs, faulty)
    second = _list(db_client, faulty)

    def content(page: dict) -> list[dict]:
        return [
            {k: v for k, v in item.items() if k not in ("id", "incident_id")}
            for item in page["items"]
        ]

    assert content(first) == content(second)
    assert db.scalar(select(func.count()).select_from(DetectionResult)) == second["total"]

    _detect(db_client, jobs, faulty, threshold=20, persistence=30)
    assert _list(db_client, faulty, detector="stat")["total"] < sum(
        d["detector"] == "stat" for d in second["items"]
    )


def test_results_are_paginated(db_client: TestClient, jobs: HeldJobRunner, faulty: str) -> None:
    _detect(db_client, jobs, faulty)
    everything = _list(db_client, faulty)

    page = _list(db_client, faulty, limit=2, offset=1)

    assert page["total"] == everything["total"] == len(everything["items"])
    assert page["items"] == everything["items"][1:3]


def test_detection_conflicts(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, faulty: str
) -> None:
    def code(response) -> tuple[int, str]:
        return response.status_code, response.json()["error"]["code"]

    queued = _start(db_client, db)["id"]
    assert code(db_client.post(f"{URL}/{queued}/detect")) == (409, "run_not_completed")
    assert code(db_client.get(f"{URL}/{faulty}/detections")) == (409, "detection_not_completed")
    assert code(db_client.post(f"{URL}/{uuid.uuid4()}/detect")) == (404, "run_not_found")
    invalid = db_client.post(f"{URL}/{faulty}/detect", json={"threshold": 1})
    assert code(invalid) == (422, "validation_error")

    assert db_client.post(f"{URL}/{faulty}/detect").status_code == 202
    assert code(db_client.post(f"{URL}/{faulty}/detect")) == (409, "detection_in_progress")


def test_failed_detection_keeps_the_run_and_can_be_retried(
    db_client: TestClient, jobs: HeldJobRunner, faulty: str, monkeypatch
) -> None:
    def explode(*_args):
        raise RuntimeError

    with monkeypatch.context() as patch:
        patch.setattr(service, "detect", explode)
        _detect(db_client, jobs, faulty)
    status = db_client.get(f"{URL}/{faulty}/status").json()
    assert (status["status"], status["detection_status"]) == ("completed", "failed")

    _detect(db_client, jobs, faulty)
    assert _list(db_client, faulty)["total"] > 0


def test_recovery_fails_an_interrupted_detection_but_not_its_run(
    db_client: TestClient, db: Session, faulty: str
) -> None:
    db_client.post(f"{URL}/{faulty}/detect")

    recover(db)
    db.expire_all()

    status = db_client.get(f"{URL}/{faulty}/status").json()
    assert (status["status"], status["detection_status"]) == ("completed", "failed")


def test_telemetry_can_include_the_normal_range(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, faulty: str
) -> None:
    def series(component: str, metric: str) -> dict:
        response = db_client.get(
            f"{URL}/{faulty}/telemetry",
            params={
                "component_id": _component_id(db, component),
                "metric": metric,
                "include_bounds": True,
            },
        )
        return response.json()["series"][0]

    _detect(db_client, jobs, faulty, threshold=6)

    values = generate_normal(MEDIUM, 10_001, 360)["CELL-01", "traffic_load_mbps"]
    low, high = bounds("traffic_load_mbps", values, StatConfig(threshold=6))
    actual = series("CELL-01", "traffic_load_mbps")["bounds"]
    assert actual[0] == [None, None]  # not enough history yet
    np.testing.assert_allclose(actual[100:], np.column_stack((low, high))[100:], rtol=1e-5)

    latency = series("LINK-BH-01", "latency_ms")["bounds"]
    assert all(low is None for low, _ in latency)
    assert latency[100][1] is not None
