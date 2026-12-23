import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.public import Investigation, SimulationRun, TelemetrySeries
from app.models.public import NetworkComponent as Component
from app.services.simulation.telemetry import RUN_EPOCH
from tests.conftest import HeldJobRunner
from tests.test_incidents_api import INCIDENTS, _detected, _fault_incident, _get
from tests.test_simulations_api import URL


@pytest.fixture
def incident(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> dict:
    run_id = _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")
    return _fault_incident(db_client, run_id)


def _investigate(client: TestClient, incident_id: str, **body):
    return client.post(f"{INCIDENTS}/{incident_id}/investigate", json=body)


def test_investigating_stores_a_grounded_diagnosis(
    db_client: TestClient, db: Session, incident: dict
) -> None:
    url = f"{INCIDENTS}/{incident['id']}"
    assert incident["investigation"] is None
    missing = db_client.get(f"{url}/investigation")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "investigation_not_found"

    response = _investigate(db_client, incident["id"], provider="demo")

    assert response.status_code == 200, response.text
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["primary_hypothesis"] == "transport_link_degradation"
    assert diagnosis["root_component"] == "LINK-BH-01"
    assert diagnosis["incident_id"] == incident["display_id"]
    assert (diagnosis["provider"], diagnosis["is_fallback"]) == ("demo", False)
    assert _get(db_client, f"{url}/investigation") == response.json()
    assert _get(db_client, url)["investigation"] == {
        "headline": "Transport link degradation on LINK-BH-01",
        "confidence": diagnosis["confidence"],
        "abstained": False,
    }

    # Every value must be found in the database, at the time it claims.
    assert len(diagnosis["evidence"]) >= 10
    for item in diagnosis["evidence"]:
        values = db.scalar(
            select(TelemetrySeries.values)
            .join(Component, Component.id == TelemetrySeries.component_id)
            .where(
                TelemetrySeries.run_id == uuid.UUID(incident["run_id"]),
                TelemetrySeries.metric_name == item["metric"],
                Component.component_key == item["component_key"],
            )
        )
        elapsed = datetime.fromisoformat(item["at"]) - RUN_EPOCH
        point = int(elapsed.total_seconds() // 60)
        assert values[point] == item["observed_value"]


def test_asking_again_returns_the_same_investigation(
    db_client: TestClient, db: Session, jobs: HeldJobRunner, incident: dict
) -> None:
    first = _investigate(db_client, incident["id"]).json()
    second = _investigate(db_client, incident["id"]).json()

    assert second == first
    assert db.scalar(select(func.count()).select_from(Investigation)) == 1

    # Detecting again makes new incidents, which nobody has investigated.
    db_client.post(f"{URL}/{incident['run_id']}/detect")
    jobs.run_all()
    assert _fault_incident(db_client, incident["run_id"])["investigation"] is None
    assert db.scalar(select(func.count()).select_from(Investigation)) == 0


def test_errors(db_client: TestClient, db: Session, incident: dict) -> None:
    def code(response) -> tuple[int, str]:
        return response.status_code, response.json()["error"]["code"]

    unknown = str(uuid.uuid4())
    assert code(_investigate(db_client, unknown)) == (404, "incident_not_found")
    assert code(db_client.get(f"{INCIDENTS}/{unknown}/investigation")) == (
        404,
        "incident_not_found",
    )
    assert code(_investigate(db_client, incident["id"], provider="llm")) == (
        409,
        "ai_not_configured",
    )
    assert _investigate(db_client, incident["id"], provider="magic").status_code == 422
    assert _investigate(db_client, incident["id"], hint="the backhaul").status_code == 422

    run = SimulationRun.id == uuid.UUID(incident["run_id"])
    db.execute(update(SimulationRun).where(run).values(is_showcase=True))
    assert code(_investigate(db_client, incident["id"])) == (409, "showcase_read_only")

    db.execute(update(SimulationRun).where(run).values(is_showcase=False))
    assert _investigate(db_client, incident["id"]).status_code == 200
    db.execute(update(SimulationRun).where(run).values(is_showcase=True))
    assert _investigate(db_client, incident["id"]).status_code == 200  # a stored one is fine

    db.execute(update(SimulationRun).where(run).values(expires_at=func.now()))
    assert code(_investigate(db_client, incident["id"])) == (404, "incident_not_found")
