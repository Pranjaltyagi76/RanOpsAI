import json
import uuid
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.versions import AGENT_DEMO_VERSION, SCORING_VERSION, SIM_VERSION
from app.models.public import (
    BenchmarkCaseResult,
    BenchmarkRun,
    DetectionResult,
    Incident,
    SimulationRun,
    TelemetrySeries,
)
from app.services.benchmarks import service, suites
from app.services.benchmarks.comparison import METRICS, compare
from app.services.evaluation.summary import summarize
from app.services.jobs.recovery import INTERRUPTED, recover
from app.services.topology.blueprints import DEMO_SMALL
from tests.conftest import HeldJobRunner

URL = "/api/v1/benchmarks"
SUITE = "slice-v1"

PERFECT = {
    **asdict(summarize([])),
    **{m.name: 1.0 for m in METRICS if m.kind == "share"},
    "false_positives_per_100_series_hours": 1.0,
    "median_delay_points": 1.0,
}


def _regressions(after: dict, before: dict | None = None, *, comparable: bool = True) -> set[str]:
    changes = compare({**PERFECT, **(before or {})}, {**PERFECT, **after}, comparable=comparable)
    return {change.metric for change in changes if change.regression}


@pytest.mark.parametrize(
    ("metric", "tolerated", "too_much"),
    [
        ("root_cause_top1", 0.95, 0.94),
        ("detection_recall", 0.95, 0.94),
        ("evidence_precision", 0.95, 0.94),
        ("false_positives_per_100_series_hours", 1.2, 1.21),
        ("median_delay_points", 3, 3.5),
        ("policy_compliance", 1, 0.999),
    ],
)
def test_regression_limits(metric: str, tolerated: float, too_much: float) -> None:
    assert _regressions({metric: tolerated}) == set()
    assert _regressions({metric: too_much}) == {metric}
    assert _regressions({metric: too_much}, comparable=False) == set()


def test_regression_corner_cases() -> None:
    assert _regressions({"root_cause_top3": 0, "abstain_rate": 1}) == set()  # no rule
    # A broken rule counts even if the baseline broke it too.
    assert _regressions({"policy_compliance": 0.9}, {"policy_compliance": 0.8}) == {
        "policy_compliance"
    }
    # Abstaining every time must not look like progress.
    assert _regressions({"root_cause_top1": None}) == {"root_cause_top1"}
    assert _regressions({}, {"root_cause_top1": None}) == set()
    # The first false alarm after none at all.
    rate = "false_positives_per_100_series_hours"
    assert _regressions({rate: 0.1}, {rate: 0}) == {rate}


def test_suites_are_small_enough_for_the_server(client: TestClient) -> None:
    items = client.get(f"{URL}/suites").json()["items"]

    assert [(item["name"], item["cases"]) for item in items] == [
        ("full-v1", 30),
        (SUITE, 30),
    ]
    for suite in suites.SUITES.values():
        assert suite.size == len(list(suites.cases(suite))) <= 30


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> None:
    """The three scenarios on the small topology with one seed: 3 cases instead of 30."""
    suite = replace(suites.SLICE_V1, blueprints=(DEMO_SMALL,), seeds=range(1, 2))
    monkeypatch.setitem(suites.SUITES, SUITE, suite)


def _run(client: TestClient, jobs: HeldJobRunner, **body) -> dict:
    response = client.post(URL, json={"suite": SUITE, **body})
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "queued"
    jobs.run_all()
    detail = client.get(f"{URL}/{response.json()['id']}")
    assert detail.status_code == 200, detail.text
    return detail.json()


def _code(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_a_benchmark_stores_scores_versions_and_nothing_else(
    small: None, db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    result = _run(db_client, jobs)

    assert (result["status"], result["name"], result["error"]) == (
        "completed",
        "Default settings",
        None,
    )
    assert (result["completed_cases"], result["total_cases"], len(result["cases"])) == (3, 3, 3)
    assert tuple(result["scenarios"]) == suites.SLICE_V1.scenario_ids
    assert result["summary"]["fault_cases"] == 2
    assert result["summary"]["detection_recall"] == result["summary"]["root_cause_top1"] == 1
    assert result["scenarios"]["normal_variation"]["root_cause_top1"] is None
    configuration = result["configuration"]
    assert configuration["simulator_version"] == SIM_VERSION
    assert configuration["agent_version"] == AGENT_DEMO_VERSION
    assert configuration["scoring_version"] == SCORING_VERSION
    assert configuration["detectors"]["iforest"]["training_data_hash"]
    assert (configuration["seeds"], configuration["matching"]["tolerance_points"]) == ([1], 10)

    for table in (TelemetrySeries, SimulationRun, DetectionResult, Incident):
        assert db.scalar(select(func.count()).select_from(table)) == 0
    listed = db_client.get(URL).json()["items"]
    assert [item["id"] for item in listed] == [result["id"]]


def test_the_same_benchmark_gives_the_same_scores(
    small: None, db_client: TestClient, jobs: HeldJobRunner
) -> None:
    first, second = _run(db_client, jobs), _run(db_client, jobs)

    for part in ("summary", "scenarios", "cases", "configuration"):
        assert json.dumps(first[part]) == json.dumps(second[part])


def test_comparing_with_the_baseline(
    small: None, db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    baseline = _run(db_client, jobs)
    assert _code(db_client.get(f"{URL}/{baseline['id']}/compare")) == (404, "baseline_not_found")
    db.execute(update(BenchmarkRun).values(is_baseline=True))

    # So strict that only the other detectors are left to find something.
    deaf = _run(db_client, jobs, threshold=20, persistence=30)
    assert deaf["name"] == "Threshold 20, 30 points"
    result = db_client.get(f"{URL}/{deaf['id']}/compare").json()

    assert result["against"]["id"] == baseline["id"] and result["comparable"]
    changes = {change["metric"]: change for change in result["changes"]}
    assert set(changes) == {metric.name for metric in METRICS}
    for name, change in changes.items():
        assert change["before"] == baseline["summary"][name]
        assert change["after"] == deaf["summary"][name]

    # Other scoring rules: shown side by side, but not judged.
    db.execute(
        update(BenchmarkRun)
        .where(BenchmarkRun.id == uuid.UUID(baseline["id"]))
        .values(configuration={**baseline["configuration"], "scoring_version": "score-0"})
    )
    db.expire_all()
    result = db_client.get(f"{URL}/{deaf['id']}/compare?against={baseline['id']}").json()
    assert not result["comparable"]
    assert not any(change["regression"] for change in result["changes"])


def test_one_benchmark_at_a_time(
    small: None, db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    waiting = db_client.post(URL, json={"suite": SUITE}).json()
    assert _code(db_client.post(URL, json={"suite": SUITE})) == (409, "benchmark_in_progress")
    assert _code(db_client.get(f"{URL}/{waiting['id']}/compare?against={waiting['id']}")) == (
        409,
        "benchmark_not_completed",
    )

    recover(db)  # the server restarted
    db.expire_all()
    failed = db_client.get(f"{URL}/{waiting['id']}").json()
    assert (failed["status"], failed["error"]) == ("failed", INTERRUPTED)
    jobs.run_all()  # the job finds nothing left to do
    assert db_client.get(f"{URL}/{waiting['id']}").json()["completed_cases"] == 0


def test_a_failing_case_fails_the_benchmark(
    small: None, db_client: TestClient, jobs: HeldJobRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_case = service.run_case

    def fail_on_the_control(case, *args):
        if case.fault.scenario_id == "normal_variation":
            raise RuntimeError("boom")
        return run_case(case, *args)

    monkeypatch.setattr(service, "run_case", fail_on_the_control)
    result = _run(db_client, jobs)

    assert (result["status"], result["summary"], result["completed_cases"]) == ("failed", None, 2)
    assert "boom" not in result["error"]


def test_old_benchmarks_make_room_but_baselines_stay(
    small: None, db_client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "KEEP_BENCHMARKS", 3)
    for age in range(1, 7):
        db.add(
            BenchmarkRun(
                name=f"{age} days old",
                scenario_suite_version=SUITE,
                configuration={"cases": 0},
                status="completed",
                is_baseline=age == 6,
                is_showcase=age == 5,
                created_at=datetime.now(UTC) - timedelta(days=age),
            )
        )
    db.commit()

    assert db_client.post(URL, json={"suite": SUITE}).status_code == 202

    names = [item["name"] for item in db_client.get(URL).json()["items"]]
    # The showcase is listed first, then newest first.
    assert names == ["5 days old", "Default settings", *(f"{age} days old" for age in (1, 2, 6))]


def test_errors_and_rate_limit(small: None, db_client: TestClient, db: Session) -> None:
    unknown = f"{URL}/{uuid.uuid4()}"
    assert _code(db_client.get(unknown)) == (404, "benchmark_not_found")
    assert _code(db_client.get(f"{unknown}/compare")) == (404, "benchmark_not_found")
    assert db_client.post(URL, json={"suite": SUITE, "threshold": 1}).status_code == 422
    assert db_client.post(URL, json={"suite": SUITE, "name": "mine"}).status_code == 422
    assert db.scalar(select(func.count()).select_from(BenchmarkCaseResult)) == 0

    codes = [_code(db_client.post(URL, json={"suite": "nope"})) for _ in range(4)]
    # Refused bodies do not count, unknown suites do.
    assert codes == [(404, "suite_not_found")] * 3 + [(429, "rate_limited")]
