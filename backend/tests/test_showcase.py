"""The pre-computed showcase (RANOps_AI_PROJECT.md §14): complete, permanent, read-only."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.seeds import SHOWCASE_SEEDS
from app.models.public import BenchmarkRun, Incident, SimulationRun
from app.services.jobs.cleanup import clean_up
from scripts.showcase import seed_showcase

API = "/api/v1"


def test_without_a_showcase_the_dashboard_has_none(db_client: TestClient) -> None:
    assert db_client.get(f"{API}/dashboard").json()["showcase"] is None


def test_the_showcase_is_complete_and_read_only(db_client: TestClient, db: Session) -> None:
    showcase = seed_showcase(db, Settings(app_env="test"))
    assert showcase.created

    run = db.get(SimulationRun, showcase.run_id)
    assert run.is_showcase and run.expires_at is None
    assert run.random_seed in SHOWCASE_SEEDS
    benchmark = db.get(BenchmarkRun, showcase.benchmark_id)
    assert benchmark.is_showcase and benchmark.status == "completed"

    run_url = f"{API}/simulations/{run.id}"
    assert db_client.get(run_url).json()["is_showcase"] is True
    scores = db_client.get(f"{run_url}/evaluation")
    assert scores.status_code == 200
    assert scores.json()["truth"]["scenario_id"] == "backhaul_degradation"
    incident = db.scalar(select(Incident).where(Incident.run_id == run.id).limit(1))
    assert db_client.get(f"{API}/incidents/{incident.id}/investigation").status_code == 200
    assert db_client.get(f"{API}/reports/incidents/{incident.id}").status_code == 200

    assert db_client.post(f"{run_url}/detect").json()["error"]["code"] == "showcase_read_only"
    patch = db_client.patch(f"{API}/incidents/{incident.id}", json={"status": "resolved"})
    assert patch.json()["error"]["code"] == "showcase_read_only"

    assert incident.status == "resolved"  # a finished example is not an active incident
    dashboard = db_client.get(f"{API}/dashboard").json()
    assert dashboard["showcase"]["run"]["id"] == str(run.id)
    assert dashboard["showcase"]["incident"]["id"] == str(incident.id)
    assert dashboard["showcase"]["benchmark_id"] == str(benchmark.id)
    assert all(item["id"] != str(incident.id) for item in dashboard["severe_incidents"])
    listed = db_client.get(f"{API}/benchmarks").json()["items"]
    assert listed[0]["id"] == str(benchmark.id)

    clean_up(db)
    assert db.get(SimulationRun, run.id) is not None

    again = seed_showcase(db, Settings(app_env="test"))
    assert (again.run_id, again.benchmark_id, again.created) == (run.id, benchmark.id, False)
    assert db.scalar(select(func.count()).where(SimulationRun.is_showcase)) == 1
