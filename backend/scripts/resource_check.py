"""Resource check (RANOps_AI_PROJECT.md §16, context/performance_review.md PB-02 and PB-12).

    python -m scripts.resource_check

Runs the whole public workflow once through the API in this fresh process: simulate a backhaul
fault on demo-medium, detect, investigate every incident, evaluate, open the incident report,
run the `slice-v1` benchmark and open its report. Then prints one JSON line with the peak memory
of the process and the bytes the run stored, and deletes what it made.

Writes to DATABASE_URL, which must be migrated. Without Docker this is an indication, not the
512 MB container test: the same Python, libraries and data, but not the same limits.
"""

import json
import sys
import time
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.main import create_app
from app.models.public import BenchmarkRun, NetworkComponent, SimulationRun, Topology
from scripts.seed import seed_all

API = "/api/v1"
TIMEOUT_SECONDS = 600


def peak_memory_mb() -> float:
    """Peak resident memory of this process: RSS on Linux and macOS, working set on Windows."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        info = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        info.restype = wintypes.BOOL
        counters = Counters(cb=ctypes.sizeof(Counters))
        if not info(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return counters.PeakWorkingSetSize / 2**20
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 2**20 if sys.platform == "darwin" else peak / 2**10  # bytes / kilobytes


def _ok(response: Any, status: int = 200) -> Any:
    if response.status_code != status:
        raise SystemExit(f"{response.request.method} {response.request.url}: {response.text}")
    return response.json() if "json" in response.headers.get("content-type", "") else response


def _wait(client: TestClient, url: str, field: str) -> None:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        state = _ok(client.get(url))[field]
        if state == "completed":
            return
        if state == "failed":
            raise SystemExit(f"{url}: {field} failed")
        time.sleep(1)  # as the frontend polls; faster would run into the rate limit
    raise SystemExit(f"{url}: still not finished after {TIMEOUT_SECONDS} s")


def workflow(client: TestClient, session: Session, made: list[uuid.UUID]) -> None:
    """Appends the run's id and then the benchmark's to `made` as soon as they exist."""
    topology, target = session.execute(
        select(Topology.id, NetworkComponent.id)
        .join(Topology, Topology.id == NetworkComponent.topology_id)
        .where(Topology.key == "demo-medium", NetworkComponent.component_key == "LINK-BH-01")
    ).one()
    body = {
        "topology_id": str(topology),
        "seed": 10_001,
        "scenario": {"id": "backhaul_degradation", "target_component_id": str(target)},
    }
    run = _ok(client.post(f"{API}/simulations", json=body), 202)
    made.append(uuid.UUID(run["id"]))
    run_url = f"{API}/simulations/{run['id']}"
    _wait(client, f"{run_url}/status", "status")

    _ok(client.post(f"{run_url}/detect"), 202)
    _wait(client, f"{run_url}/status", "detection_status")
    _ok(client.get(f"{run_url}/telemetry", params={"component_id": str(target)}))

    incidents = _ok(client.get(f"{API}/incidents", params={"run_id": run["id"]}))["items"]
    for incident in incidents:
        _ok(client.post(f"{API}/incidents/{incident['id']}/investigate", json={}))
    _ok(client.post(f"{run_url}/evaluate"))
    if incidents:
        _ok(client.get(f"{API}/reports/incidents/{incidents[0]['id']}"))

    benchmark = _ok(client.post(f"{API}/benchmarks", json={"suite": "slice-v1"}), 202)
    made.append(uuid.UUID(benchmark["id"]))
    _wait(client, f"{API}/benchmarks/{benchmark['id']}", "status")
    _ok(client.get(f"{API}/reports/benchmarks/{benchmark['id']}"))
    _ok(client.get(f"{API}/dashboard"))


def main() -> int:
    if not get_settings().database_url:
        print("Set DATABASE_URL to a migrated database first.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session, session.begin():
        seed_all(session)

    made: list[uuid.UUID] = []
    with TestClient(create_app()) as client, Session(get_engine()) as session:
        try:
            started = time.perf_counter()
            workflow(client, session, made)
            seconds = time.perf_counter() - started
            stored = session.scalar(
                text(
                    "SELECT coalesce(sum(pg_column_size(t.*)), 0) FROM telemetry_series t"
                    " WHERE run_id = :id"
                ),
                {"id": made[0]},
            )
            peak = peak_memory_mb()
        finally:
            # Also after a failure: what is left behind would disturb other tests.
            session.rollback()
            session.execute(delete(SimulationRun).where(SimulationRun.id.in_(made)))
            session.execute(delete(BenchmarkRun).where(BenchmarkRun.id.in_(made)))
            session.commit()

    print(
        json.dumps(
            {
                "peak_memory_mb": round(peak, 1),
                "run_telemetry_bytes": int(stored or 0),
                "workflow_seconds": round(seconds, 1),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
