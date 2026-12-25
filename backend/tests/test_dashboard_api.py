from datetime import UTC, datetime, timedelta

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.public import NetworkComponent, SimulationRun, TelemetrySeries
from app.services.dashboard.service import LISTED
from tests.conftest import HeldJobRunner
from tests.test_incidents_api import INCIDENTS, _detected, _get, _patch
from tests.test_simulations_api import URL, _start

DASHBOARD = "/api/v1/dashboard"


def _mean(db: Session, run_id: str, metric: str, component_type: str | None = None) -> float:
    query = (
        select(TelemetrySeries.values)
        .join(NetworkComponent, NetworkComponent.id == TelemetrySeries.component_id)
        .where(TelemetrySeries.run_id == run_id, TelemetrySeries.metric_name == metric)
    )
    if component_type:
        query = query.where(NetworkComponent.component_type == component_type)
    return float(np.nanmean(np.array(db.scalars(query).all(), dtype=float)))


def test_an_empty_demo_has_nothing_to_show(db_client: TestClient) -> None:
    assert _get(db_client, DASHBOARD) == {
        "simulations": 0,
        "unresolved_incidents": 0,
        "anomalies": 0,
        "network": None,
        "latest_runs": [],
        "severe_incidents": [],
        "showcase": None,
    }


def test_the_numbers_match_the_lists(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run_id = _detected(db_client, db, jobs, "ru_failure", "RU-01")
    incidents = _get(db_client, INCIDENTS, run_id=run_id)["items"]
    waiting = _start(db_client, db, seed=10_002)

    overview = _get(db_client, DASHBOARD)

    assert overview["simulations"] == 2
    assert overview["latest_runs"] == _get(db_client, URL)["items"]
    assert overview["anomalies"] == sum(i["detection_count"] for i in incidents) > 0
    assert overview["unresolved_incidents"] == len(incidents)
    severe = [i for i in incidents if i["severity"] in ("high", "critical")]
    assert overview["severe_incidents"] == severe != []

    # The newest run has no telemetry yet, so the network is judged by the one before it.
    network = overview["network"]
    assert network["run"]["id"] == run_id != waiting["id"]
    assert np.isclose(network["availability_pct"], _mean(db, run_id, "availability"))
    assert np.isclose(network["latency_ms"], _mean(db, run_id, "latency_ms", "ue_group"))
    assert np.isclose(network["packet_loss_pct"], _mean(db, run_id, "packet_loss_pct", "ue_group"))


def test_resolved_incidents_and_expired_runs_do_not_count(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run_id = _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")
    before = _get(db_client, DASHBOARD)
    incident = before["severe_incidents"][0]

    assert _patch(db_client, incident["id"], "investigating").status_code == 200
    assert _get(db_client, DASHBOARD)["unresolved_incidents"] == before["unresolved_incidents"]
    assert _patch(db_client, incident["id"], "resolved").status_code == 200
    after = _get(db_client, DASHBOARD)
    assert after["unresolved_incidents"] == before["unresolved_incidents"] - 1
    assert incident["id"] not in [i["id"] for i in after["severe_incidents"]]

    db.execute(
        update(SimulationRun)
        .where(SimulationRun.id == run_id)
        .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
    )
    gone = _get(db_client, DASHBOARD)
    assert (gone["simulations"], gone["anomalies"], gone["network"]) == (0, 0, None)


def test_lists_are_short(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> None:
    for seed in range(10_001, 10_002 + LISTED):
        _start(db_client, db, seed=seed)

    overview = _get(db_client, DASHBOARD)

    assert overview["simulations"] == LISTED + 1
    assert len(overview["latest_runs"]) == LISTED
