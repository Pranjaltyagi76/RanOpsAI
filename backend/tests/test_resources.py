"""Resource test (RANOps_AI_PROJECT.md §16): the whole workflow fits the free-tier budget.

Runs `scripts.resource_check` in its own process, so the memory it reports is one visitor's
workflow on a fresh server, not the peak of the test session.
"""

import json
import os
import subprocess
import sys

from sqlalchemy import Engine

from tests.conftest import BACKEND_DIR, REAL_DATABASE_URL

PEAK_MEMORY_BUDGET_MB = 400  # context/performance_review.md PB-02; the instance has 512 MB
RUN_STORAGE_BUDGET_BYTES = 500_000  # PB-12


def test_the_whole_workflow_fits_the_free_tier(migrated_engine: Engine) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "scripts.resource_check"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": REAL_DATABASE_URL or "", "APP_ENV": "test"},
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    measured = json.loads(result.stdout.strip().splitlines()[-1])

    assert 0 < measured["peak_memory_mb"] < PEAK_MEMORY_BUDGET_MB, measured
    assert 0 < measured["run_telemetry_bytes"] < RUN_STORAGE_BUDGET_BYTES, measured
