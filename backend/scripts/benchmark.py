"""Run a benchmark suite from the command line (context/benchmark.md §3).

    python -m scripts.benchmark
    python -m scripts.benchmark --first-seed 101             # same cases, seeds nobody tuned on
    python -m scripts.benchmark --threshold 3.5              # other detector settings
    python -m scripts.benchmark --suite full-v1 --seeds 10   # a larger suite: 100 cases
    python -m scripts.benchmark --save-as-baseline           # store it as the suite's reference

Works in memory and needs no database, except with --save-as-baseline, which writes to
DIRECT_DATABASE_URL (or DATABASE_URL) exactly what the server would.
"""

import argparse
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.benchmarks import service
from app.services.benchmarks.orchestrator import run_case
from app.services.benchmarks.suites import SUITES, cases
from app.services.detection.engine import DetectorConfig
from app.services.detection.stat import StatConfig
from app.services.evaluation.scoring import Outcome, RunScore
from app.services.evaluation.summary import summarize_scenarios


class RunNow:
    """A job runner without a queue."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def submit(self, job, *args, **kwargs) -> None:
        job(self._session, *args, **kwargs)


def current_commit() -> str:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=Path(__file__).parent, capture_output=True, text=True, check=True
        ).stdout.strip()

    changed = git("status", "--porcelain", "--untracked-files=no")
    return git("rev-parse", "HEAD") + ("-modified" if changed else "")


def save(suite_name: str, detectors: DetectorConfig) -> int:
    settings = get_settings()
    if not settings.migration_database_url:
        print("Set DIRECT_DATABASE_URL (or DATABASE_URL) before saving.", file=sys.stderr)
        return 1
    engine = create_engine(settings.migration_database_url)
    with Session(engine, expire_on_commit=False) as session:
        benchmark = service.start_benchmark(
            session,
            RunNow(session),
            suite_name=suite_name,
            detectors=detectors,
            abstain_threshold=settings.abstain_threshold,
            commit=current_commit(),
            is_baseline=True,
        ).benchmark
        print(f"{benchmark.status}: {benchmark.id} ({benchmark.name})")
    engine.dispose()
    return 0 if benchmark.status == "completed" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=SUITES, default="slice-v1")
    parser.add_argument("--first-seed", type=int)
    parser.add_argument("--threshold", type=float, default=StatConfig.threshold)
    parser.add_argument("--persistence", type=int, default=StatConfig.persistence)
    parser.add_argument("--seeds", type=int, help="how many seeds per case (default: the suite's)")
    parser.add_argument("--save-as-baseline", action="store_true")
    args = parser.parse_args()

    suite = SUITES[args.suite]
    detectors = DetectorConfig(
        stat=StatConfig(threshold=args.threshold, persistence=args.persistence)
    )
    if args.save_as_baseline:
        if args.first_seed is not None or args.seeds is not None:
            parser.error("a baseline needs the seeds of its suite")
        return save(suite.name, detectors)

    if args.seeds is not None and not 1 <= args.seeds <= 99:
        parser.error("--seeds must be between 1 and 99")
    first = suite.seeds.start if args.first_seed is None else args.first_seed
    count = len(suite.seeds) if args.seeds is None else args.seeds
    suite = replace(suite, seeds=range(first, first + count))
    print(f"{suite.size} cases of {suite.name}, seeds {first}-{first + count - 1}")

    started = time.perf_counter()
    scores: dict[str, list[RunScore]] = defaultdict(list)
    for case in cases(suite):
        score = run_case(case, detectors, get_settings().abstain_threshold)
        scores[case.fault.scenario_id].append(score)
        for incident in score.incidents:
            if incident.outcome != Outcome.RIGHT:
                print(
                    f"{incident.outcome}: {case.fault.scenario_id} {case.fault.severity} on "
                    f"{case.fault.target_key}, {case.topology.key} seed {case.seed}, "
                    f"{incident.incident_id} ({incident.role}): {incident.hypothesis}"
                )
    overall, per_scenario = summarize_scenarios(scores)

    columns = [asdict(overall), *(asdict(summary) for summary in per_scenario.values())]
    print(f"\n{'':38}{'suite':>12}" + "".join(f"{name[:20]:>22}" for name in per_scenario))
    for name in columns[0]:
        cells = [column[name] for column in columns]
        texts = ["-" if c is None else f"{c:.3f}" if isinstance(c, float) else c for c in cells]
        print(f"{name:38}{texts[0]:>12}" + "".join(f"{text:>22}" for text in texts[1:]))
    print(f"\n{time.perf_counter() - started:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
