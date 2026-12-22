import threading

import pytest

from app.services.jobs import runner as runner_module
from app.services.jobs.recovery import recover_on_startup
from app.services.jobs.runner import ThreadJobRunner


class _FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> ThreadJobRunner:
    monkeypatch.setattr(runner_module, "new_session", _FakeSession)
    return ThreadJobRunner()


def test_jobs_run_one_at_a_time_in_order(runner: ThreadJobRunner) -> None:
    events: list[str] = []
    done = threading.Event()

    def job(_session, name: str) -> None:
        events.append(f"start {name}")
        threading.Event().wait(0.02)
        events.append(f"end {name}")

    for name in ("a", "b", "c"):
        runner.submit(job, name)
    runner.submit(lambda _session: done.set())

    assert done.wait(5)
    assert events == ["start a", "end a", "start b", "end b", "start c", "end c"]
    runner.shutdown()


def test_a_crashing_job_does_not_stop_the_next_one(runner: ThreadJobRunner) -> None:
    done = threading.Event()

    def crash(_session) -> None:
        raise RuntimeError("boom")

    runner.submit(crash)
    runner.submit(lambda _session: done.set())

    assert done.wait(5)
    runner.shutdown()


def test_startup_recovery_tolerates_a_missing_database() -> None:
    recover_on_startup()
