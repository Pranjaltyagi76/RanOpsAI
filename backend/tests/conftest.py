import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import limiter
from app.db import session as db_session
from app.main import create_app
from app.services.jobs.runner import get_job_runner
from app.services.topology import service as topology_service
from scripts.seed import seed_all

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Captured before the environment is isolated, for tests that need the CI PostgreSQL service.
REAL_DATABASE_URL = os.getenv("DATABASE_URL")

_SETTINGS_ENV_VARS = [name.upper() for name in Settings.model_fields]

# Hold the real cached callables: tests may monkeypatch the module attributes.
_CACHED = (get_settings, db_session.get_engine, db_session._session_factory)


def _clear_caches() -> None:
    for cached in _CACHED:
        cached.cache_clear()
    topology_service.clear_cache()
    limiter.reset()


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Run every test with no app env vars and no `.env` file, so CI variables cannot leak in."""
    for name in _SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # Settings reads `.env` relative to the working directory.
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture
def settings() -> Settings:
    return Settings(app_env="test")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    """Run Alembic in its own process against the test database, never the one in `.env`."""
    url = REAL_DATABASE_URL or ""
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": url, "DIRECT_DATABASE_URL": url},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    if not REAL_DATABASE_URL:
        pytest.skip("needs a real PostgreSQL: set DATABASE_URL")
    result = run_alembic("upgrade", "head")
    assert result.returncode == 0, result.stderr
    engine = db_session.build_engine(REAL_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def db(migrated_engine: Engine) -> Iterator[Session]:
    """A seeded session whose changes are rolled back after the test."""
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            seed_all(session)
            yield session
        transaction.rollback()


class HeldJobRunner:
    """Collects jobs so a test decides when they run, inside its own transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._pending: list = []

    def submit(self, job, *args, **kwargs) -> None:
        self._pending.append((job, args, kwargs))

    def run_all(self) -> None:
        while self._pending:
            job, args, kwargs = self._pending.pop(0)
            job(self._session, *args, **kwargs)


@pytest.fixture
def jobs(db: Session) -> HeldJobRunner:
    return HeldJobRunner(db)


@pytest.fixture
def db_client(client: TestClient, db: Session, jobs: HeldJobRunner) -> TestClient:
    client.app.dependency_overrides[db_session.get_session] = lambda: db
    client.app.dependency_overrides[get_job_runner] = lambda: jobs
    return client
