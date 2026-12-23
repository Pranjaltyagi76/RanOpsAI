import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.public import DetectionResult, Incident, SimulationRun
from app.services.detection import service as detection
from tests.conftest import HeldJobRunner
from tests.test_simulations_api import URL, _component_id, _start, _topology_id

INCIDENTS = "/api/v1/incidents"


def _detected(
    client: TestClient,
    db: Session,
    jobs: HeldJobRunner,
    scenario_id: str,
    target: str,
    *,
    seed: int = 10_001,
) -> str:
    """Id of a run whose detection has finished."""
    scenario = {"id": scenario_id, "target_component_id": _component_id(db, target)}
    run = _start(client, db, seed=seed, scenario=scenario)
    jobs.run_all()
    assert client.post(f"{URL}/{run['id']}/detect").status_code == 202
    jobs.run_all()
    return run["id"]


@pytest.fixture
def run_id(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> str:
    return _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")


def _get(client: TestClient, url: str, **params) -> dict:
    response = client.get(url, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _fault_incident(client: TestClient, run_id: str) -> dict:
    """The incident of the injected fault; a false alarm may have made another one."""
    items = _get(client, INCIDENTS, run_id=run_id)["items"]
    return next(item for item in items if "LINK-BH-01" in item["component_keys"])


def _patch(client: TestClient, incident_id: str, status: str):
    return client.patch(f"{INCIDENTS}/{incident_id}", json={"status": status})


def test_from_a_detection_to_its_incident(db_client: TestClient, run_id: str) -> None:
    detections = _get(db_client, f"{URL}/{run_id}/detections", limit=100)["items"]
    assert all(d["incident_id"] for d in detections)
    detection_ = next(d for d in detections if d["component_key"] == "LINK-BH-01")

    incident = _get(db_client, f"{INCIDENTS}/{detection_['incident_id']}")

    assert incident["display_id"] == detection_["incident_display_id"]
    assert incident["title"].endswith(" anomaly on LINK-BH-01 + 4 related components")
    assert (incident["severity"], incident["status"]) == ("high", "open")
    assert incident["started_at"] == "2026-01-01T03:00:00Z"
    assert incident["run_id"] == run_id

    evidence = _get(db_client, f"{URL}/{run_id}/detections", incident_id=incident["id"], limit=100)[
        "items"
    ]
    assert len(evidence) == incident["detection_count"] > 5
    components = incident["components"]
    assert [c["component_key"] for c in components] == incident["component_keys"]
    assert components[0]["component_key"] == "LINK-BH-01"
    for component in components:
        own = [d for d in evidence if d["component_id"] == component["id"]]
        assert component["detection_count"] == len(own)
        assert component["started_at"] == min(d["started_at"] for d in own)
        assert component["ended_at"] == max(d["ended_at"] for d in own)
    assert incident["ended_at"] == max(d["ended_at"] for d in evidence)


def test_incidents_are_numbered_per_run_and_listed_newest_run_first(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, run_id: str
) -> None:
    other = _detected(db_client, db, jobs, "cell_congestion", "CELL-01")
    # Inside one test transaction both runs were created at the same moment.
    db.execute(
        update(SimulationRun)
        .where(SimulationRun.id == uuid.UUID(run_id))
        .values(created_at=SimulationRun.created_at - timedelta(minutes=1))
    )

    page = _get(db_client, INCIDENTS, limit=100)

    runs = [item["run_id"] for item in page["items"]]
    assert page["total"] == len(runs)
    assert runs == sorted(runs, key=[other, run_id].index)
    for id_ in (other, run_id):
        numbers = [item["display_id"] for item in page["items"] if item["run_id"] == id_]
        assert numbers == [f"INC-{n:04d}" for n in range(1, len(numbers) + 1)]
    assert _get(db_client, INCIDENTS, limit=1, offset=1)["items"] == page["items"][1:2]


def test_filters(db_client: TestClient, db: Session, jobs: HeldJobRunner, run_id: str) -> None:
    _detected(db_client, db, jobs, "cell_congestion", "CELL-01")
    incident = _fault_incident(db_client, run_id)
    assert _patch(db_client, incident["id"], "resolved").status_code == 200
    everything = _get(db_client, INCIDENTS, limit=100)["items"]

    def ids(**params) -> set[str]:
        return {item["id"] for item in _get(db_client, INCIDENTS, limit=100, **params)["items"]}

    def expected(condition) -> set[str]:
        return {item["id"] for item in everything if condition(item)}

    assert ids(run_id=run_id) == expected(lambda i: i["run_id"] == run_id)
    assert ids(status="resolved") == {incident["id"]}
    assert ids(status="open") == expected(lambda i: i["status"] == "open") != set()
    assert ids(severity="high") == expected(lambda i: i["severity"] == "high") != set()
    assert ids(component_key="CELL-01") == expected(lambda i: "CELL-01" in i["component_keys"])
    assert ids(component_key="CELL-01") not in (set(), expected(lambda i: True))
    assert ids(component_key="NOPE") == set()
    assert ids(status="open", component_key="LINK-BH-01") == set()

    # Incidents active at some moment of the range; both ends are included.
    assert incident["id"] in ids(**{"from": incident["ended_at"]})
    assert incident["id"] in ids(to=incident["started_at"])
    assert incident["id"] in ids(**{"from": "2026-01-01T03:10:00Z", "to": "2026-01-01T03:11:00Z"})
    assert incident["id"] not in ids(to="2026-01-01T02:59:00Z")
    assert incident["id"] not in ids(**{"from": "2026-01-01T05:00:00Z"})

    assert db_client.get(INCIDENTS, params={"severity": "huge"}).status_code == 422
    assert db_client.get(INCIDENTS, params={"from": "2026-01-01T03:00:00"}).status_code == 422


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        (["investigating", "resolved", "open", "resolved"], True),
        (["investigating", "open"], True),
        (["open"], True),  # already open: nothing to change
        (["resolved", "investigating"], False),
    ],
)
def test_status_transitions(
    db_client: TestClient, run_id: str, path: list[str], allowed: bool
) -> None:
    incident = _fault_incident(db_client, run_id)

    for status in path[:-1]:
        response = _patch(db_client, incident["id"], status)
        assert response.status_code == 200
        assert response.json()["status"] == status
    response = _patch(db_client, incident["id"], path[-1])

    stored = _get(db_client, f"{INCIDENTS}/{incident['id']}")
    if allowed:
        assert response.status_code == 200
        assert response.json() == stored
        assert stored["status"] == path[-1]
        assert path[-1] not in stored["allowed_statuses"]
    else:
        error = response.json()["error"]
        assert (response.status_code, error["code"]) == (409, "invalid_status_transition")
        assert error["details"] == {"allowed": stored["allowed_statuses"]} == {"allowed": ["open"]}
        assert stored["status"] == path[-2]


def test_patch_accepts_only_a_known_status(db_client: TestClient, run_id: str) -> None:
    url = f"{INCIDENTS}/{_fault_incident(db_client, run_id)['id']}"

    for body in ({"status": "closed"}, {}, {"status": "resolved", "title": "Mine"}):
        assert db_client.patch(url, json=body).status_code == 422
    unknown = _patch(db_client, str(uuid.uuid4()), "resolved")
    assert (unknown.status_code, unknown.json()["error"]["code"]) == (404, "incident_not_found")


def test_showcase_is_read_only(db_client: TestClient, db: Session, run_id: str) -> None:
    incident = _fault_incident(db_client, run_id)
    db.execute(update(SimulationRun).values(is_showcase=True))

    for response in (
        _patch(db_client, incident["id"], "resolved"),
        db_client.post(f"{URL}/{run_id}/detect"),
    ):
        assert (response.status_code, response.json()["error"]["code"]) == (
            409,
            "showcase_read_only",
        )
    detail = _get(db_client, f"{INCIDENTS}/{incident['id']}")
    assert (detail["status"], detail["allowed_statuses"]) == ("open", [])


def test_detecting_again_replaces_the_incidents(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, run_id: str
) -> None:
    before = _fault_incident(db_client, run_id)
    _patch(db_client, before["id"], "resolved")

    db_client.post(f"{URL}/{run_id}/detect")
    jobs.run_all()

    after = _fault_incident(db_client, run_id)
    assert after["status"] == "open"
    assert after["title"] == before["title"]
    assert db_client.get(f"{INCIDENTS}/{before['id']}").status_code == 404
    listed = _get(db_client, INCIDENTS, run_id=run_id)["items"]
    assert db.scalar(select(func.count()).select_from(DetectionResult)) == sum(
        item["detection_count"] for item in listed
    )


def test_a_failed_detection_keeps_the_earlier_incidents(
    db_client: TestClient, jobs: HeldJobRunner, run_id: str, monkeypatch
) -> None:
    before = _get(db_client, INCIDENTS, run_id=run_id)

    def explode(*_args, **_kwargs):
        raise RuntimeError

    monkeypatch.setattr(detection, "_row", explode)  # after the incidents were replaced
    db_client.post(f"{URL}/{run_id}/detect")
    jobs.run_all()

    assert _get(db_client, f"{URL}/{run_id}/status")["detection_status"] == "failed"
    assert _get(db_client, INCIDENTS, run_id=run_id) == before


def test_incidents_disappear_with_their_run(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    incident = _fault_incident(db_client, run_id)
    run = db.get(SimulationRun, uuid.UUID(run_id))

    run.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    assert _get(db_client, INCIDENTS)["total"] == 0
    assert db_client.get(f"{INCIDENTS}/{incident['id']}").status_code == 404
    assert _patch(db_client, incident["id"], "resolved").status_code == 404

    db.delete(run)
    db.flush()
    assert db.scalar(select(func.count()).select_from(Incident)) == 0


def test_topology_shows_the_state_of_one_run(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    graph = f"/api/v1/topologies/{_topology_id(db)}/graph"

    def abnormal(**params) -> dict[str, str]:
        nodes = _get(db_client, graph, **params)["nodes"]
        return {n["component_key"]: n["status"] for n in nodes if n["status"] != "normal"}

    incidents = _get(db_client, INCIDENTS, run_id=run_id)["items"]
    affected = {key for incident in incidents for key in incident["component_keys"]}
    assert abnormal() == {}
    assert abnormal(run_id=run_id) == dict.fromkeys(affected, "degraded")

    # An outage makes the component critical.
    link = _component_id(db, "LINK-BH-01")
    row = db.scalars(select(DetectionResult).where(DetectionResult.component_id == link)).first()
    row.evidence = {**row.evidence, "severity": "critical"}
    db.flush()
    assert abnormal(run_id=run_id)["LINK-BH-01"] == "critical"
    component = _get(db_client, f"/api/v1/components/{link}", run_id=run_id)
    assert component["status"] == "critical"

    for incident in incidents:
        _patch(db_client, incident["id"], "resolved")
    assert abnormal(run_id=run_id) == {}


def test_topology_state_needs_a_run_of_that_topology(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    small = f"/api/v1/topologies/{_topology_id(db, 'demo-small')}/graph"

    wrong = db_client.get(small, params={"run_id": run_id})
    unknown = db_client.get(small, params={"run_id": str(uuid.uuid4())})

    assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "run_topology_mismatch")
    assert (unknown.status_code, unknown.json()["error"]["code"]) == (404, "run_not_found")
