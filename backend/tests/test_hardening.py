"""Phase 10: admin clean-up, request limits, and the address the rate limits key on."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.middleware import MAX_BODY_BYTES, register_request_middleware
from app.core.rate_limit import client_address
from app.main import create_app
from app.models.public import AiUsage, SimulationRun, Topology
from app.services.jobs.cleanup import AI_USAGE_DAYS, clean_up

TOKEN = "a-long-random-admin-token-for-tests"


def _app_client(settings: Settings) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


# --- admin access -------------------------------------------------------------------------------


def test_cleanup_is_off_without_a_token(client: TestClient) -> None:
    response = client.post("/api/v1/admin/cleanup", headers={"X-Admin-Token": "anything"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "admin_not_configured"


@pytest.mark.parametrize("headers", [{}, {"X-Admin-Token": "wrong"}, {"X-Admin-Token": ""}])
def test_cleanup_refuses_a_wrong_token(headers: dict[str, str]) -> None:
    client = _app_client(Settings(app_env="test", admin_token=TOKEN))
    response = client.post("/api/v1/admin/cleanup", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "admin_token_invalid"
    assert TOKEN not in response.text


def test_admin_routes_are_not_in_the_public_schema(client: TestClient) -> None:
    assert not any("/admin" in path for path in client.get("/openapi.json").json()["paths"])


def test_cleanup_with_the_token(db_client: TestClient, db: Session) -> None:
    settings = Settings(app_env="test", admin_token=TOKEN)
    db_client.app.dependency_overrides[get_settings] = lambda: settings
    response = db_client.post("/api/v1/admin/cleanup", headers={"X-Admin-Token": TOKEN})
    assert response.status_code == 200
    assert set(response.json()) == {"runs_deleted", "ai_usage_rows_deleted"}


# --- clean-up -----------------------------------------------------------------------------------


def _run(db: Session, *, expired: bool, showcase: bool = False) -> SimulationRun:
    topology_id = db.scalar(select(Topology.id).limit(1))
    now = datetime.now(UTC)
    run = SimulationRun(
        topology_id=topology_id,
        label="test",
        random_seed=10_001,
        simulator_version="test",
        run_parameters={"points": 240, "interval_seconds": 60},
        is_showcase=showcase,
        expires_at=now - timedelta(hours=1) if expired else now + timedelta(hours=1),
    )
    db.add(run)
    db.flush()
    return run


def test_cleanup_deletes_expired_runs_and_keeps_the_rest(db: Session) -> None:
    expired = _run(db, expired=True)
    live = _run(db, expired=False)
    showcase = _run(db, expired=True, showcase=True)
    today = datetime.now(UTC).date()
    db.add_all(
        [
            AiUsage(usage_date=today, provider="gemini", request_count=3),
            AiUsage(
                usage_date=today - timedelta(days=AI_USAGE_DAYS + 1),
                provider="gemini",
                request_count=1,
            ),
        ]
    )
    db.flush()
    ids = (expired.id, live.id, showcase.id)

    result = clean_up(db)

    assert result.runs_deleted >= 1
    assert result.ai_usage_rows_deleted == 1
    db.expire_all()
    kept = set(db.scalars(select(SimulationRun.id).where(SimulationRun.id.in_(ids))))
    assert kept == {live.id, showcase.id}
    assert db.scalar(select(func.count()).select_from(AiUsage)) == 1


# --- request limits -----------------------------------------------------------------------------


def test_a_body_over_64_kb_is_refused(client: TestClient) -> None:
    body = b'{"points": 240, "padding": "' + b"x" * MAX_BODY_BYTES + b'"}'
    response = client.post(
        "/api/v1/simulations", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_a_chunked_body_over_64_kb_is_refused(client: TestClient) -> None:
    def chunks():
        for _ in range(5):
            yield b"x" * (MAX_BODY_BYTES // 4)

    response = client.post(
        "/api/v1/simulations", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413


def test_a_small_body_reaches_the_route() -> None:
    app = FastAPI()
    register_request_middleware(app)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    response = TestClient(app).post("/echo", content=b"y" * 1000)
    assert response.json() == {"size": 1000}


def test_unknown_fields_are_rejected(db_client: TestClient) -> None:
    response = db_client.post("/api/v1/simulations", json={"points": 240, "fault": {"x": 1}})
    assert response.status_code == 422


@pytest.mark.parametrize("points", [239, 721, -1])
def test_run_length_outside_the_limits_is_rejected(db_client: TestClient, points: int) -> None:
    assert db_client.post("/api/v1/simulations", json={"points": points}).status_code == 422


def test_a_strange_request_id_is_replaced(client: TestClient) -> None:
    sent = "x" * 65
    assert client.get("/health", headers={"X-Request-ID": sent}).headers["X-Request-ID"] != sent
    assert client.get("/health", headers={"X-Request-ID": "ok-1"}).headers["X-Request-ID"] == "ok-1"


# --- client address -----------------------------------------------------------------------------


def _request(forwarded: list[str], hops: int, peer: str = "10.0.0.9") -> Request:
    app = FastAPI()
    app.state.trusted_proxy_hops = hops
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "app": app})


@pytest.mark.parametrize(
    ("forwarded", "hops", "expected"),
    [
        ([], 1, "10.0.0.9"),  # no proxy header: the peer
        (["203.0.113.7"], 1, "203.0.113.7"),
        (["1.2.3.4, 203.0.113.7"], 1, "203.0.113.7"),  # the client wrote 1.2.3.4 itself
        (["1.2.3.4", "203.0.113.7"], 1, "203.0.113.7"),  # the same, in two headers
        (["203.0.113.7, 198.51.100.2"], 2, "203.0.113.7"),  # two proxies
        (["203.0.113.7"], 2, "10.0.0.9"),  # fewer entries than proxies: not trusted
        (["203.0.113.7"], 0, "10.0.0.9"),  # no proxy configured: header ignored
    ],
)
def test_client_address(forwarded: list[str], hops: int, expected: str) -> None:
    assert client_address(_request(forwarded, hops)) == expected


def test_a_forged_forwarded_for_does_not_escape_the_limit() -> None:
    client = _app_client(Settings(app_env="test", rate_limit_default="3/minute"))
    statuses = [
        client.get(
            "/api/v1/scenarios", headers={"X-Forwarded-For": f"9.9.9.{i}, 203.0.113.7"}
        ).status_code
        for i in range(4)
    ]
    assert statuses[-1] == 429
