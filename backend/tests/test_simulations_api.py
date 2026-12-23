import uuid
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.versions import SIM_VERSION
from app.main import create_app
from app.models.public import NetworkComponent, SimulationRun, TelemetrySeries, Topology
from app.services.jobs.recovery import INTERRUPTED, recover
from app.services.simulation import runs
from app.services.simulation.generator import generate_normal
from tests.conftest import HeldJobRunner
from tests.test_generator import MEDIUM

URL = "/api/v1/simulations"


def _topology_id(db: Session, key: str = "demo-medium") -> str:
    return str(db.scalar(select(Topology.id).where(Topology.key == key)))


def _component_id(db: Session, component_key: str) -> str:
    return str(
        db.scalar(
            select(NetworkComponent.id)
            .join(Topology, Topology.id == NetworkComponent.topology_id)
            .where(Topology.key == "demo-medium", NetworkComponent.component_key == component_key)
        )
    )


def _start(client: TestClient, db: Session, **body) -> dict:
    response = client.post(URL, json={"topology_id": _topology_id(db), **body})
    assert response.status_code == 202, response.text
    return response.json()


@pytest.fixture
def completed(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> dict:
    run = _start(db_client, db, seed=10_001, points=720)
    jobs.run_all()
    return run


def test_run_goes_from_queued_to_completed(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run = _start(db_client, db)
    assert (run["status"], run["points"], run["interval_seconds"]) == ("queued", 360, 60)
    assert run["simulator_version"] == SIM_VERSION
    assert run["random_seed"] >= 10_000

    jobs.run_all()

    status = db_client.get(f"{URL}/{run['id']}/status").json()
    assert status == {
        "id": run["id"],
        "status": "completed",
        "stage": None,
        "error": None,
        "detection_status": None,
    }
    detail = db_client.get(f"{URL}/{run['id']}").json()
    assert detail["started_at"] <= detail["completed_at"]
    lifetime = datetime.fromisoformat(detail["expires_at"]) - datetime.now(UTC)
    assert timedelta(hours=23) < lifetime <= timedelta(hours=24)


def test_stored_telemetry_equals_regenerated_telemetry(completed: dict, db: Session) -> None:
    expected = generate_normal(MEDIUM, seed=10_001, points=720)
    rows = db.execute(
        select(NetworkComponent.component_key, TelemetrySeries.metric_name, TelemetrySeries.values)
        .join(NetworkComponent, NetworkComponent.id == TelemetrySeries.component_id)
        .where(TelemetrySeries.run_id == uuid.UUID(completed["id"]))
    ).all()

    assert len(rows) == len(expected) == 99
    for component, metric, values in rows:
        assert np.array(values, dtype=np.float32).tobytes() == expected[component, metric].tobytes()


def test_default_medium_run_stores_less_than_half_a_megabyte(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run = _start(db_client, db)
    jobs.run_all()

    size = db.scalar(
        text("SELECT sum(pg_column_size(t.*)) FROM telemetry_series t WHERE run_id = :id"),
        {"id": run["id"]},
    )

    assert size < 500_000


def test_failed_run_reports_a_generic_error(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, monkeypatch
) -> None:
    def explode(*_args):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(runs, "generate_normal", explode)
    run = _start(db_client, db)
    jobs.run_all()

    status = db_client.get(f"{URL}/{run['id']}/status").json()
    assert status["status"] == "failed"
    assert status["error"] == "The simulation failed unexpectedly."


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"points": 239}, "validation_error"),
        ({"points": 721}, "run_too_long"),
        ({"seed": 1500}, "validation_error"),
        ({"scenario_id": "cell_outage"}, "validation_error"),
    ],
)
def test_invalid_requests_are_rejected(
    db_client: TestClient, db: Session, body: dict, code: str
) -> None:
    response = db_client.post(URL, json={"topology_id": _topology_id(db), **body})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_unknown_topology_and_run_return_404(db_client: TestClient) -> None:
    created = db_client.post(URL, json={"topology_id": str(uuid.uuid4())})

    assert created.json()["error"]["code"] == "topology_not_found"
    assert db_client.get(f"{URL}/{uuid.uuid4()}").json()["error"]["code"] == "run_not_found"


def test_list_is_newest_first_and_paginated(db_client: TestClient, db: Session) -> None:
    ids = [_start(db_client, db)["id"] for _ in range(3)]
    now = datetime.now(UTC)
    for age, run_id in enumerate(reversed(ids)):
        db.get(SimulationRun, uuid.UUID(run_id)).created_at = now - timedelta(minutes=age)
    db.commit()

    page = db_client.get(URL, params={"limit": 2}).json()

    assert page["total"] == 3
    assert [run["id"] for run in page["items"]] == [ids[2], ids[1]]


def test_telemetry_returns_every_metric_of_the_component(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    body = db_client.get(
        f"{URL}/{completed['id']}/telemetry", params={"component_id": _component_id(db, "RU-01")}
    ).json()

    assert body["component_key"] == "RU-01"
    assert [s["metric"] for s in body["series"]] == [
        "availability",
        "tx_power_dbm",
        "temperature_c",
    ]
    first = body["series"][0]
    assert (first["unit"], first["downsampled"], first["range"]) == ("%", True, None)
    assert len(first["points"]) == 360
    assert first["points"][1][0] == "2026-01-01T00:02:00Z"


def test_telemetry_time_range_is_inclusive_and_keeps_full_resolution(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    body = db_client.get(
        f"{URL}/{completed['id']}/telemetry",
        params={
            "component_id": _component_id(db, "LINK-BH-01"),
            "metric": "latency_ms",
            "from": "2026-01-01T01:00:00Z",
            "to": "2026-01-01T02:00:00Z",
        },
    ).json()

    (series,) = body["series"]
    expected = generate_normal(MEDIUM, seed=10_001, points=720)["LINK-BH-01", "latency_ms"]
    assert series["downsampled"] is False
    assert series["points"][0][0] == "2026-01-01T01:00:00Z"
    assert series["points"][-1][0] == "2026-01-01T02:00:00Z"
    np.testing.assert_allclose([v for _, v in series["points"]], expected[60:121], rtol=1e-5)


def test_telemetry_range_outside_the_run_is_empty(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    for params in ({"from": "2027-01-01T00:00:00Z"}, {"to": "2025-01-01T00:00:00Z"}):
        response = db_client.get(
            f"{URL}/{completed['id']}/telemetry",
            params={"component_id": _component_id(db, "RU-01"), **params},
        )
        assert response.status_code == 200
        assert all(s["points"] == [] for s in response.json()["series"])


def test_telemetry_can_include_the_range_per_bucket(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    body = db_client.get(
        f"{URL}/{completed['id']}/telemetry",
        params={
            "component_id": _component_id(db, "CELL-01"),
            "metric": "sinr_db",
            "max_points": 100,
            "include_range": True,
        },
    ).json()

    (series,) = body["series"]
    assert len(series["points"]) == len(series["range"]) == 90
    assert all(
        low <= value <= high
        for (_, value), (low, high) in zip(series["points"], series["range"], strict=True)
    )


def test_telemetry_errors(db_client: TestClient, db: Session, completed: dict) -> None:
    def code(run_id: str, **params) -> tuple[int, str]:
        response = db_client.get(f"{URL}/{run_id}/telemetry", params=params)
        return response.status_code, response.json()["error"]["code"]

    ru = _component_id(db, "RU-01")
    other = str(
        db.scalar(
            select(NetworkComponent.id).where(
                NetworkComponent.topology_id == uuid.UUID(_topology_id(db, "demo-small"))
            )
        )
    )
    queued = _start(db_client, db)["id"]

    assert code(queued, component_id=ru) == (409, "run_not_completed")
    assert code(completed["id"], component_id=other) == (404, "component_not_found")
    assert code(completed["id"], component_id=ru, metric="sinr_db") == (404, "metric_not_found")
    assert code(completed["id"]) == (422, "validation_error")


def test_expired_runs_disappear_and_are_deleted_on_the_next_start(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    db.get(SimulationRun, uuid.UUID(completed["id"])).expires_at = datetime(2026, 1, 1, tzinfo=UTC)
    db.commit()

    assert db_client.get(f"{URL}/{completed['id']}").status_code == 404
    assert db_client.get(URL).json()["total"] == 0

    _start(db_client, db)

    assert db.scalar(select(func.count()).select_from(SimulationRun)) == 1
    assert db.scalar(select(func.count()).select_from(TelemetrySeries)) == 0


def test_new_runs_are_refused_when_the_demo_is_full(db_client: TestClient, db: Session) -> None:
    limited = Settings(app_env="test", max_visitor_runs=1)
    db_client.app.dependency_overrides[get_settings] = lambda: limited
    _start(db_client, db)

    response = db_client.post(URL, json={"topology_id": _topology_id(db)})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "run_capacity_reached"


def test_starting_runs_is_rate_limited(db_client: TestClient, db: Session) -> None:
    for _ in range(10):
        _start(db_client, db)

    response = db_client.post(URL, json={"topology_id": _topology_id(db)})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert int(response.headers["Retry-After"]) == 3600


def test_every_route_but_health_has_a_default_limit() -> None:
    settings = Settings(app_env="test", rate_limit_default="2/minute")
    client = TestClient(create_app(settings))

    codes = [client.get("/api/v1/topologies").status_code for _ in range(3)]
    assert codes == [503, 503, 429]  # 503: no database in this test

    limited = client.get("/api/v1/simulations", headers={"Origin": "http://localhost:5173"})
    assert limited.status_code == 429
    assert limited.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert client.get("/health").status_code == 200


def test_recovery_fails_interrupted_runs_and_keeps_finished_ones(
    db_client: TestClient, db: Session, completed: dict
) -> None:
    queued = _start(db_client, db)["id"]
    running = _start(db_client, db)["id"]
    db.get(SimulationRun, uuid.UUID(running)).status = "running"
    db.commit()

    recover(db)
    db.expire_all()

    for run_id in (queued, running):
        status = db_client.get(f"{URL}/{run_id}/status").json()
        assert (status["status"], status["error"]) == ("failed", INTERRUPTED)
    assert db_client.get(f"{URL}/{completed['id']}/status").json()["status"] == "completed"


def test_showcase_runs_never_expire(db: Session) -> None:
    db.add(
        SimulationRun(
            topology_id=uuid.UUID(_topology_id(db)),
            label="Showcase",
            is_showcase=True,
            status="completed",
            random_seed=2000,
            simulator_version=SIM_VERSION,
            expires_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    db.flush()

    assert runs.delete_expired_runs(db) == 0
