import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.enums import FaultSeverity
from app.core.versions import SCORING_VERSION
from app.models.evaluation import RunFaultConfig
from app.models.public import EvaluationResult, Incident, SimulationRun
from app.services.benchmarks import orchestrator
from app.services.benchmarks.suites import Case
from app.services.detection.engine import DEFAULT_CONFIG
from app.services.faults.injector import FaultConfig
from app.services.investigation import context
from tests.conftest import HeldJobRunner
from tests.test_generator import MEDIUM
from tests.test_incidents_api import INCIDENTS, _detected, _get
from tests.test_simulations_api import URL, _start


def _investigate_all(client: TestClient, run_id: str) -> list[dict]:
    incidents = _get(client, INCIDENTS, run_id=run_id)["items"]
    for incident in incidents:
        response = client.post(f"{INCIDENTS}/{incident['id']}/investigate", json={})
        assert response.status_code == 200, response.text
    return incidents


def _code(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.fixture
def run_id(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> str:
    return _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")


def test_the_truth_is_revealed_only_after_the_investigation(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    run_url = f"{URL}/{run_id}"
    assert _code(db_client.get(f"{run_url}/evaluation")) == (404, "evaluation_not_found")

    early = db_client.post(f"{run_url}/evaluate")
    assert _code(early) == (409, "investigation_incomplete")
    assert early.json()["error"]["details"]["incidents"][0] == "INC-0001"
    assert "backhaul" not in early.text and "transport_link" not in early.text

    _investigate_all(db_client, run_id)
    before = _get(db_client, run_url), _get(db_client, INCIDENTS, run_id=run_id)
    assert _code(db_client.get(f"{run_url}/evaluation")) == (404, "evaluation_not_found")

    response = db_client.post(f"{run_url}/evaluate")

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scoring_version"] == SCORING_VERSION
    assert result["truth"] == {
        "root_cause": "transport_link_degradation",
        "affected_component_keys": ["LINK-BH-01", "UEG-01", "UEG-02", "UEG-03", "UEG-04"],
        "scenario_id": "backhaul_degradation",
        "scenario_name": "Backhaul degradation",
        "target_component_key": "LINK-BH-01",
        "severity": "medium",
        "started_at": "2026-01-01T03:00:00Z",
        "ended_at": "2026-01-01T04:00:00Z",
    }
    scores = result["scores"]
    assert scores["diagnosis"]["root_cause_top1"] and scores["diagnosis"]["root_component_hit"]
    assert scores["detection"]["is_fault"] and scores["detection"]["delay_points"] <= 5
    main = next(i for i in scores["incidents"] if i["role"] == "main")
    assert main["outcome"] == "right" and all(main["policy"].values())
    # Every other response stays as it was: the truth appears in this one only.
    assert (_get(db_client, run_url), _get(db_client, INCIDENTS, run_id=run_id)) == before


def test_scores_are_repeatable_and_stored_once(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    _investigate_all(db_client, run_id)
    first = db_client.post(f"{URL}/{run_id}/evaluate").json()

    assert db_client.post(f"{URL}/{run_id}/evaluate").json() == first
    assert _get(db_client, f"{URL}/{run_id}/evaluation") == first
    assert db.scalar(select(func.count()).select_from(EvaluationResult)) == 1

    # Other scoring rules: computed again, with the same result.
    db.execute(update(EvaluationResult).values(scoring_version="old", metrics={}))
    assert db_client.post(f"{URL}/{run_id}/evaluate").json()["scores"] == first["scores"]
    assert db.scalar(select(func.count()).select_from(EvaluationResult)) == 1


def test_detecting_again_makes_scores_out_of_date(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    run = _start(db_client, db, seed=10_001)
    jobs.run_all()
    assert _code(db_client.post(f"{URL}/{run['id']}/evaluate")) == (409, "detection_not_completed")

    def detect(**body) -> None:
        assert db_client.post(f"{URL}/{run['id']}/detect", json=body).status_code == 202
        jobs.run_all()

    detect(threshold=20)
    _investigate_all(db_client, run["id"])
    result = db_client.post(f"{URL}/{run['id']}/evaluate").json()
    # Started without a scenario: nothing was wrong, and there is no diagnosis to judge.
    assert result["truth"]["root_cause"] == "no_fault"
    assert result["truth"]["scenario_id"] is result["truth"]["started_at"] is None
    assert result["scores"]["diagnosis"] is None
    assert db.scalar(select(EvaluationResult.investigation_id)) is None

    detect(threshold=2, persistence=1)
    assert _code(db_client.get(f"{URL}/{run['id']}/evaluation")) == (404, "evaluation_not_found")
    _investigate_all(db_client, run["id"])
    again = db_client.post(f"{URL}/{run['id']}/evaluate").json()
    assert len(again["scores"]["incidents"]) > len(result["scores"]["incidents"])


def _as_stored(seen: context.InvestigationContext) -> dict:
    """PostgreSQL returns a float32 as its shortest decimal: 6.1 instead of 6.0999999."""
    content = seen.model_dump()
    for series in content["series"]:
        series["values"] = np.array(series["values"], dtype=np.float32).tolist()
    return content


def test_a_benchmark_case_scores_like_the_same_stored_run(
    db_client: TestClient, db: Session, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _investigate_all(db_client, run_id)
    stored = db_client.post(f"{URL}/{run_id}/evaluate").json()["scores"]
    contexts = [
        context.load(db, id_)
        for id_ in db.scalars(
            select(Incident.id)
            .where(Incident.run_id == uuid.UUID(run_id))
            .order_by(Incident.number)
        )
    ]
    given = []
    score_run = orchestrator.score_run

    def spy(incidents, *args, **kwargs):
        given.extend(incident.context for incident in incidents)
        return score_run(incidents, *args, **kwargs)

    monkeypatch.setattr(orchestrator, "score_run", spy)
    fault = FaultConfig("backhaul_degradation", "LINK-BH-01", FaultSeverity.MEDIUM, 180, 240)
    score = orchestrator.run_case(Case(MEDIUM, 10_001, fault), DEFAULT_CONFIG, 0.5)

    assert [_as_stored(c) for c in given] == [_as_stored(c) for c in contexts]
    assert score.detection.true_positives == stored["detection"]["true_positives"]
    assert score.diagnosis.evidence_recall == stored["diagnosis"]["evidence_recall"]
    assert [i.outcome for i in score.incidents] == [i["outcome"] for i in stored["incidents"]]


def test_showcase_and_unknown_runs(db_client: TestClient, db: Session, run_id: str) -> None:
    _investigate_all(db_client, run_id)
    db.execute(update(SimulationRun).values(is_showcase=True))
    assert _code(db_client.post(f"{URL}/{run_id}/evaluate")) == (409, "showcase_read_only")
    db.execute(update(SimulationRun).values(is_showcase=False))
    assert db_client.post(f"{URL}/{run_id}/evaluate").status_code == 200
    db.execute(update(SimulationRun).values(is_showcase=True))
    assert db_client.post(f"{URL}/{run_id}/evaluate").status_code == 200  # a stored one is fine

    unknown = f"{URL}/{uuid.uuid4()}"
    assert _code(db_client.post(f"{unknown}/evaluate")) == (404, "run_not_found")
    assert _code(db_client.get(f"{unknown}/evaluation")) == (404, "run_not_found")
    assert db.scalar(select(func.count()).select_from(RunFaultConfig)) == 1  # nothing changed
