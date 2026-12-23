"""The optional AI provider. No test talks to a real one."""

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.public import AiUsage, Investigation
from app.services.investigation import llm, quota
from app.services.investigation.graph import investigate
from app.services.investigation.providers import DemoInvestigationProvider
from tests.conftest import HeldJobRunner
from tests.test_incidents_api import INCIDENTS, _detected, _fault_incident
from tests.test_investigation import CELL, LINK, LINK_FAULT, _context

KEY = "test-key-that-must-stay-secret"


def _hypotheses(*items: tuple[str, str]) -> str:
    return json.dumps({"hypotheses": [{"fault_type": f, "component": c} for f, c in items]})


GOOD = _hypotheses(("transport_link_degradation", LINK), ("cell_congestion", CELL))


def _reply(name: str, text: str) -> httpx.Response:
    if name == "gemini":
        body = {
            "candidates": [
                {"content": {"parts": [{"text": "hmm", "thought": True}, {"text": text}]}}
            ]
        }
    else:
        body = {"choices": [{"message": {"content": text}}]}
    return httpx.Response(200, json=body)


class FakeApi:
    """Answers with the given replies in turn, then repeats the last one."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.requests: list[dict] = []
        self.replies: list = []
        monkeypatch.setattr(httpx, "post", self._post)

    def _post(self, url: str, **request) -> httpx.Response:
        self.requests.append({"url": url, **request})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    return FakeApi(monkeypatch)


def _run(name: str = "gemini", reserve=lambda: True):
    provider = llm.LlmInvestigationProvider(name, KEY, llm.DEFAULT_MODELS[name], reserve)
    return investigate(lambda: _context(LINK_FAULT), provider, 0.5)["diagnosis"]


@pytest.mark.parametrize("name", ["gemini", "groq"])
def test_the_rules_verify_what_the_model_proposes(api: FakeApi, name: str) -> None:
    api.replies = [_reply(name, GOOD)]

    result = _run(name)

    assert (result.provider, result.is_fallback) == (name, False)
    assert (result.primary_hypothesis, result.root_component) == (
        "transport_link_degradation",
        LINK,
    )
    # Only what the model named was tested, besides "nothing is wrong".
    assert {h.hypothesis for h in result.hypotheses} == {
        "transport_link_degradation",
        "cell_congestion",
        "no_fault",
    }
    (request,) = api.requests
    assert KEY not in request["url"] and KEY not in json.dumps(request["json"])
    assert KEY in "".join(request["headers"].values())
    assert request["timeout"] <= 20


def test_a_wrong_proposal_gets_no_support(api: FakeApi) -> None:
    api.replies = [_reply("gemini", _hypotheses(("cell_congestion", CELL)))]

    result = _run()

    assert not result.is_fallback
    assert result.abstained
    assert result.confidence < 0.5


@pytest.mark.parametrize(
    "bad",
    [
        httpx.ReadTimeout("slow"),
        httpx.Response(503),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"candidates": []}),
        _reply("gemini", "I think it is the link."),
        _reply("gemini", _hypotheses(("alien_attack", LINK))),
        _reply("gemini", _hypotheses(("cell_congestion", LINK))),  # a link is no cell
        _reply("gemini", _hypotheses(("cell_congestion", "CELL-99"))),
    ],
)
def test_two_retries_then_the_rules_answer(api: FakeApi, bad) -> None:
    api.replies = [bad, bad, _reply("gemini", GOOD)]
    assert not _run().is_fallback
    assert len(api.requests) == 3

    api.requests.clear()
    api.replies = [bad]
    result = _run()
    assert len(api.requests) == 3
    assert (result.provider, result.is_fallback) == ("gemini", True)
    rules = investigate(lambda: _context(LINK_FAULT), DemoInvestigationProvider(), 0.5)
    same = {"provider", "is_fallback", "agent_version"}
    assert result.model_dump(exclude=same) == rules["diagnosis"].model_dump(exclude=same)


@pytest.mark.parametrize("status", [400, 401, 403, 429])
def test_a_refusal_is_not_retried(api: FakeApi, status: int) -> None:
    api.replies = [httpx.Response(status)]

    assert _run().is_fallback
    assert len(api.requests) == 1


def test_every_attempt_needs_a_reservation(api: FakeApi) -> None:
    api.replies = [httpx.Response(500)]
    allowed = iter([True, False])

    assert _run(reserve=lambda: next(allowed)).is_fallback
    assert len(api.requests) == 1


def test_the_counter_stops_at_the_cap_and_starts_again_every_day(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not quota.reserve(db, "gemini", 0)
    assert [quota.reserve(db, "gemini", 2) for _ in range(4)] == [True, True, False, False]
    assert db.scalar(select(AiUsage.request_count)) == 2
    assert quota.remaining(db, "gemini", 2) == 0
    assert quota.remaining(db, "gemini", 1) == 0  # the cap was lowered

    tomorrow = datetime.now(UTC).date().replace(year=2100)
    monkeypatch.setattr(quota, "_today", lambda: tomorrow)
    assert quota.remaining(db, "gemini", 2) == 2
    assert quota.reserve(db, "gemini", 2)


@pytest.fixture
def incident(db_client: TestClient, db: Session, jobs: HeldJobRunner) -> str:
    run_id = _detected(db_client, db, jobs, "backhaul_degradation", "LINK-BH-01")
    return _fault_incident(db_client, run_id)["id"]


def _enable(client: TestClient, **changes) -> None:
    values = {"ai_provider": "gemini", "gemini_api_key": KEY, "ai_daily_cap": 3, **changes}
    settings = Settings(app_env="test", **values)
    client.app.dependency_overrides[get_settings] = lambda: settings


def _ask(client: TestClient, incident_id: str, provider: str = "llm"):
    return client.post(f"{INCIDENTS}/{incident_id}/investigate", json={"provider": provider})


def test_an_answer_is_kept_and_a_fallback_is_tried_again(
    db_client: TestClient, db: Session, api: FakeApi, incident: str
) -> None:
    _enable(db_client)
    rules = _ask(db_client, incident, "demo").json()
    assert not api.requests  # never without being asked

    api.replies = [httpx.Response(429)]
    fallback = _ask(db_client, incident)
    assert fallback.status_code == 200, fallback.text
    diagnosis = fallback.json()["diagnosis"]
    assert (diagnosis["provider"], diagnosis["is_fallback"]) == ("gemini", True)

    api.replies = [_reply("gemini", GOOD)]
    answer = _ask(db_client, incident).json()
    assert not answer["diagnosis"]["is_fallback"]
    assert answer["diagnosis"]["agent_version"] == "agent-llm-1.0.0 (gemini-3.5-flash-lite)"
    assert _ask(db_client, incident).json() == answer
    assert len(api.requests) == 2
    assert db_client.get("/api/v1/ai").json() == {
        "enabled": True,
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "daily_cap": 3,
        "remaining_today": 1,
    }
    # The rules keep their own answer.
    assert _ask(db_client, incident, "demo").json() == rules
    count = select(func.count()).select_from(Investigation)
    assert db.scalar(count.where(Investigation.incident_id == uuid.UUID(incident))) == 2


def test_a_used_up_cap_means_rules_and_no_request(
    db_client: TestClient, api: FakeApi, incident: str
) -> None:
    _enable(db_client, ai_daily_cap=0)

    assert _ask(db_client, incident).json()["diagnosis"]["is_fallback"]
    assert not api.requests
    assert db_client.get("/api/v1/ai").json()["remaining_today"] == 0


def test_asking_the_ai_has_its_own_limit(
    db_client: TestClient, api: FakeApi, incident: str
) -> None:
    _enable(db_client)
    api.replies = [_reply("gemini", GOOD)]

    codes = [_ask(db_client, incident).status_code for _ in range(6)]

    assert codes == [200] * 5 + [429]
    assert _ask(db_client, incident, "demo").status_code == 200


@pytest.mark.parametrize("changes", [{"ai_provider": "demo"}, {"gemini_api_key": None}])
def test_without_provider_or_key_there_is_no_ai(
    db_client: TestClient, api: FakeApi, incident: str, changes: dict
) -> None:
    before = _ask(db_client, incident, "demo").json()
    _enable(db_client, **changes)

    refused = _ask(db_client, incident)

    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "ai_not_configured")
    assert db_client.get("/api/v1/ai").json() == {
        "enabled": False,
        "provider": "demo",
        "model": None,
        "daily_cap": 0,
        "remaining_today": 0,
    }
    assert db_client.get("/health").json()["ai_provider"] == "demo"
    assert _ask(db_client, incident, "demo").json() == before
    assert not api.requests
