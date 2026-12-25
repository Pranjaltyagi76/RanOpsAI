import base64
import hashlib
import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.metrics import METRICS
from app.core.versions import AGENT_DEMO_VERSION, SCORING_VERSION, SIM_VERSION, STAT_VERSION
from app.models.public import BenchmarkRun, Incident, SimulationRun
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.faults.templates import TEMPLATES
from app.services.reports import charts
from app.services.reports.rendering import measure, number, readable, share
from app.services.simulation.telemetry import SeriesSlice
from tests.architecture.test_no_leak import TARGETS
from tests.conftest import HeldJobRunner
from tests.test_benchmarks import _run, small  # noqa: F401
from tests.test_evaluation_api import _investigate_all
from tests.test_incidents_api import INCIDENTS, _detected, _fault_incident, _get
from tests.test_simulations_api import URL

REPORTS = "/api/v1/reports"


def _report(client: TestClient, path: str, status: int = 200) -> str:
    response = client.get(f"{REPORTS}/{path}")
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    return response.text


def _text(html: str) -> str:
    """What a reader sees, on one line."""
    body = re.sub(r"<(style|script)>.*?</\1>", " ", html, flags=re.DOTALL)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))


@pytest.fixture
def run_id(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> str:
    return _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")


def test_an_incident_report_grows_with_the_work_on_it(db_client: TestClient, run_id: str) -> None:
    incident = _fault_incident(db_client, run_id)
    path = f"incidents/{incident['id']}"

    detected = _text(_report(db_client, path))
    assert incident["title"] in detected and incident["display_id"] in detected
    assert "has not been investigated yet" in detected
    assert "revealed only after the run has been scored" in detected
    assert SIM_VERSION in detected and STAT_VERSION in detected and "10001" in detected
    assert "Synthetic data" in detected and "Limitations" in detected

    _investigate_all(db_client, run_id)
    html = _report(db_client, path)
    investigated = _text(html)
    diagnosis = _get(db_client, f"{INCIDENTS}/{incident['id']}/investigation")["diagnosis"]
    assert diagnosis["headline"] in investigated and AGENT_DEMO_VERSION in investigated
    assert all(item["observation"] in investigated for item in diagnosis["evidence"])
    assert all(check["text"] in investigated for check in diagnosis["recommended_checks"])
    assert html.count("<svg") == min(4, len(diagnosis["evidence"]))
    assert "revealed only after the run has been scored" in investigated

    assert db_client.post(f"{URL}/{run_id}/evaluate").status_code == 200
    scored = _text(_report(db_client, path))
    assert "Injected: Backhaul degradation on LINK-BH-01, medium severity" in scored
    assert "Its diagnosis was right" in scored and SCORING_VERSION in scored


def test_reports_do_not_reveal_the_fault_before_the_evaluation(
    db_client: TestClient, db: Session, jobs: HeldJobRunner
) -> None:
    for scenario_id in ("du_saturation", "ru_failure", "cell_outage"):
        run_id = _detected(db_client, db, jobs, scenario_id, TARGETS[scenario_id])
        for incident_id in db.scalars(select(Incident.id).where(Incident.run_id == run_id)):
            html = _report(db_client, f"incidents/{incident_id}")
            root_cause = TEMPLATES[scenario_id].root_cause
            for hidden in (scenario_id, root_cause, SCENARIOS_BY_ID[scenario_id].name):
                assert hidden not in html and readable(hidden) not in html


def test_reports_escape_and_forbid_foreign_code(
    db_client: TestClient, db: Session, run_id: str
) -> None:
    incident_id = _fault_incident(db_client, run_id)["id"]
    db.execute(
        update(Incident).where(Incident.id == incident_id).values(title="<script>alert(1)</script>")
    )

    response = db_client.get(f"{REPORTS}/incidents/{incident_id}")

    assert "<script>alert" not in response.text and "&lt;script&gt;alert" in response.text
    # The one script there is has to match its hash, or the print button does nothing.
    [script] = re.findall(r"<script>(.*?)</script>", response.text, flags=re.DOTALL)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy = response.headers["content-security-policy"]
    assert f"'sha256-{digest}'" in policy and "default-src 'none'" in policy
    assert "http://" not in response.text and "https://" not in response.text  # loads nothing
    # The tab icon is inside the page too, so the browser does not ask for /favicon.ico.
    assert '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,' in response.text
    assert "img-src data:" in policy


def test_missing_reports_are_pages_too(db_client: TestClient, db: Session, run_id: str) -> None:
    assert "Incident not found" in _report(db_client, f"incidents/{uuid.uuid4()}", 404)
    assert "Benchmark not found" in _report(db_client, f"benchmarks/{uuid.uuid4()}", 404)

    incident_id = _fault_incident(db_client, run_id)["id"]
    db.execute(update(SimulationRun).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    assert "may have expired" in _report(db_client, f"incidents/{incident_id}", 404)


@pytest.mark.usefixtures("small")
def test_benchmark_report(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> None:
    first = _run(db_client, jobs)
    path = f"benchmarks/{first['id']}"

    text = _text(_report(db_client, path))
    assert "slice-v1: default settings" in text
    assert "no other baseline of this suite" in text
    for part in (SIM_VERSION, AGENT_DEMO_VERSION, SCORING_VERSION, STAT_VERSION, "Limitations"):
        assert part in text
    for case in _get(db_client, f"/api/v1/benchmarks/{first['id']}")["cases"]:
        assert readable(case["scenario_id"]) in text and case["target_component_key"] in text

    db.execute(update(BenchmarkRun).where(BenchmarkRun.id == first["id"]).values(is_baseline=True))
    second = _run(db_client, jobs)
    stored = db.get(BenchmarkRun, uuid.UUID(second["id"]))
    worse = {**stored.aggregate_metrics["overall"], "root_cause_top1": 0.5}
    stored.aggregate_metrics = {**stored.aggregate_metrics, "overall": worse}
    db.commit()
    compared = _report(db_client, f"benchmarks/{second['id']}")
    assert "Compared with the baseline" in _text(compared)
    assert "1 regression." in _text(compared) and compared.count("(regression)") == 1

    stored.status = "failed"
    db.commit()
    assert "Only completed benchmarks" in _report(db_client, f"benchmarks/{second['id']}", 409)


def test_charts_break_at_gaps_and_stay_inside() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    times = [start + timedelta(minutes=n) for n in range(6)]
    values = [1.0, 2.0, None, None, 5.0, 3.0]
    series = SeriesSlice(METRICS["latency_ms"], times, values, values, values, False)

    chart = charts.draw("Latency", series, 1.0, times[4], times[5] + timedelta(hours=1))

    assert [len(line.split()) for line in chart.lines] == [2, 2]
    assert (chart.low, chart.high, chart.baseline) == (1, 5, chart.height)
    assert sum(chart.window) == chart.width

    silent = SeriesSlice(METRICS["latency_ms"], times, [None] * 6, [None] * 6, [None] * 6, False)
    assert charts.draw("Latency", silent, 4.0, times[0], times[5]).lines == []


@pytest.mark.parametrize(
    ("shown", "expected"),
    [
        (share(1), "100 %"),
        (share(0.9259), "92.6 %"),
        (readable("ru_failure"), "RU failure"),
        (readable("cell_congestion"), "Cell congestion"),
        (number(0), "0"),
        (number(12.3456789), "12.346"),
        (number(0.012345), "0.0123"),
        (number(-88.5), "-88.5"),
        (number(100), "100"),
        (measure(1.5, "points"), "1.5 min"),
        (measure(0.112, "rate"), "0.112"),
    ],
)
def test_numbers(shown: str, expected: str) -> None:
    assert shown == expected
    assert share(None) == number(None) == measure(None, "points") == "\N{EN DASH}"
