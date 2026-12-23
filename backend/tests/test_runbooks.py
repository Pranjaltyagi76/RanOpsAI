import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ComponentType
from app.models.public import Runbook
from app.services.faults.scenarios import SCENARIOS
from app.services.faults.templates import TEMPLATES
from app.services.runbooks import service
from app.services.runbooks.catalogue import contents, parse, runbooks
from app.services.runbooks.retrieval import retrieve

LINK, CELL, UE = ComponentType.TRANSPORT_LINK, ComponentType.CELL, ComponentType.UE_GROUP


def test_every_simulated_fault_has_a_runbook() -> None:
    assert {t.root_cause for t in TEMPLATES.values()} == set(runbooks())
    assert all(name == runbook.fault_type for name, runbook in runbooks().items())
    # Alternatives name real fault types, or the one cause outside the simulated network.
    known = {s.fault_type for s in SCENARIOS} | {"upstream_congestion"}
    assert {a for r in runbooks().values() for a in r.alternatives} <= known


def test_expected_checks_come_from_the_runbook_vocabulary() -> None:
    for template in TEMPLATES.values():
        vocabulary = {c.id for c in runbooks()[template.root_cause].safe_next_checks}
        assert set(template.expected_checks) <= vocabulary


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("cell:traffic_load_mbps:up", "cell:traffic_load:up"),
        ("cell:traffic_load_mbps:up", "cell:traffic_load_mbps:sideways"),
        ("  - cell:traffic_load_mbps:up\n", ""),  # a check without its symptom
        ("id: cell.user_latency", "id: Reboot the cell"),
        ("version: 1", "version: 1\nseverity: high"),
    ],
)
def test_a_broken_runbook_is_rejected(old: str, new: str) -> None:
    content = contents()["cell_congestion"]
    assert parse(content) == runbooks()["cell_congestion"]

    with pytest.raises(ValidationError):
        parse(content.replace(old, new, 1))


def test_retrieval_ranks_by_matching_symptoms() -> None:
    def names(*observed) -> list[str]:
        return [r.fault_type for r in retrieve(set(observed))]

    slow_users = (UE, "latency_ms", "up")
    assert names() == []
    assert names((LINK, "latency_ms", "down")) == []
    # One runbook fits a change of any single metric.
    assert set(names((LINK, "packet_loss_pct", "up"))) == {
        "transport_link_degradation",
        "kpi_drift",
    }
    assert "handover_failure" in names((CELL, "handover_failure_rate_pct", "up"))
    assert names((LINK, "latency_ms", "up"), slow_users)[0] == "transport_link_degradation"
    assert names((CELL, "prb_utilization_pct", "up"), slow_users)[0] == "cell_congestion"
    assert len(retrieve({slow_users}, limit=1)) == 1


def test_api_serves_the_newest_seeded_version(db_client: TestClient, db: Session) -> None:
    db.add(Runbook(fault_type="no_fault", title="Older", content="-", version=0))
    db.flush()
    service.seed(db)  # seeding again adds nothing

    items = db_client.get("/api/v1/runbooks").json()["items"]

    assert [i["fault_type"] for i in items] == sorted(runbooks())
    assert {i["fault_type"]: i["content"] for i in items} == contents()
    assert db.scalar(select(func.count()).select_from(Runbook)) == len(items) + 1
    assert db_client.get(f"/api/v1/runbooks/{items[0]['id']}").json() == items[0]
    missing = db_client.get("/api/v1/runbooks/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "runbook_not_found"
