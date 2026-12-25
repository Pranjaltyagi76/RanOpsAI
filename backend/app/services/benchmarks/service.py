"""Benchmark runs: start, execute as a job, read, compare."""

import logging
import time
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.enums import JobStatus
from app.core.errors import AppError, NotFoundError
from app.core.versions import AGENT_DEMO_VERSION, SCORING_VERSION, SIM_VERSION
from app.models.public import BenchmarkCaseResult, BenchmarkRun
from app.services.benchmarks import comparison
from app.services.benchmarks.orchestrator import run_case
from app.services.benchmarks.suites import SUITES, Suite, cases
from app.services.detection import iforest
from app.services.detection.engine import DEFAULT_CONFIG, DetectorConfig
from app.services.evaluation.detection_metrics import TOLERANCE_POINTS
from app.services.evaluation.scoring import RunScore
from app.services.evaluation.summary import summarize_scenarios
from app.services.incidents.grouping import MAX_GAP_POINTS, MAX_HOPS
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.jobs.runner import JobRunner

logger = logging.getLogger(__name__)

# Older ones are deleted, except baselines and the showcase: the free database is small.
KEEP_BENCHMARKS = 50

_ACTIVE = (JobStatus.QUEUED.value, JobStatus.RUNNING.value)


@dataclass(frozen=True)
class BenchmarkView:
    benchmark: BenchmarkRun
    completed_cases: int


@dataclass(frozen=True)
class Comparison:
    benchmark: BenchmarkView
    against: BenchmarkView
    comparable: bool
    changes: list[comparison.Change]


def list_suites() -> list[Suite]:
    return list(SUITES.values())


def start_benchmark(
    session: Session,
    jobs: JobRunner,
    *,
    suite_name: str,
    detectors: DetectorConfig,
    abstain_threshold: float,
    commit: str | None,
    is_baseline: bool = False,
) -> BenchmarkView:
    suite = SUITES.get(suite_name)
    if suite is None:
        raise NotFoundError("Benchmark suite not found.", code="suite_not_found")
    if session.scalar(select(BenchmarkRun.id).where(BenchmarkRun.status.in_(_ACTIVE)).limit(1)):
        raise AppError(
            "Another benchmark is still running. Please wait until it has finished.",
            code="benchmark_in_progress",
            status_code=409,
        )
    _delete_old(session)
    benchmark = BenchmarkRun(
        name=_name(detectors),
        scenario_suite_version=suite.name,
        configuration=_configuration(suite, detectors, abstain_threshold, commit),
        is_baseline=is_baseline,
    )
    session.add(benchmark)
    session.commit()
    jobs.submit(execute_benchmark, benchmark.id, suite, detectors, abstain_threshold)
    return BenchmarkView(benchmark, 0)


def _name(detectors: DetectorConfig) -> str:
    """Says what is special about it. Visitors cannot choose names: benchmarks are public."""
    if detectors == DEFAULT_CONFIG:
        return "Default settings"
    points = "point" if detectors.stat.persistence == 1 else "points"
    return f"Threshold {detectors.stat.threshold:g}, {detectors.stat.persistence} {points}"


def _configuration(
    suite: Suite, detectors: DetectorConfig, abstain_threshold: float, commit: str | None
) -> dict[str, Any]:
    """Everything needed to repeat the benchmark (context/benchmark.md §3)."""
    return {
        "cases": suite.size,
        "scenarios": list(suite.scenario_ids),
        "topologies": [blueprint.key for blueprint in suite.blueprints],
        "seeds": list(suite.seeds),
        "simulator_version": SIM_VERSION,
        "detectors": detectors.describe(),
        "agent_version": AGENT_DEMO_VERSION,
        "provider": DemoInvestigationProvider.name,
        "abstain_threshold": abstain_threshold,
        "scoring_version": SCORING_VERSION,
        "matching": {
            "tolerance_points": TOLERANCE_POINTS,
            "group_gap_points": MAX_GAP_POINTS,
            "group_hops": MAX_HOPS,
        },
        "commit": commit,
    }


def _delete_old(session: Session) -> None:
    kept = (
        select(BenchmarkRun.id)
        .where(~BenchmarkRun.is_baseline, ~BenchmarkRun.is_showcase)
        .order_by(BenchmarkRun.created_at.desc())
        .limit(KEEP_BENCHMARKS - 1)  # one is about to be added
    )
    session.execute(
        delete(BenchmarkRun).where(
            ~BenchmarkRun.is_baseline, ~BenchmarkRun.is_showcase, BenchmarkRun.id.not_in(kept)
        )
    )


def execute_benchmark(
    session: Session,
    benchmark_id: uuid.UUID,
    suite: Suite,
    detectors: DetectorConfig,
    abstain_threshold: float,
) -> None:
    """Job: run and score every case. Stores scores only; telemetry never leaves memory."""
    benchmark = session.get(BenchmarkRun, benchmark_id)
    if benchmark is None or benchmark.status != JobStatus.QUEUED:
        return
    benchmark.status = JobStatus.RUNNING.value
    session.commit()

    started = time.perf_counter()
    detector_version = ", ".join(d["version"] for d in detectors.describe().values())
    scores: dict[str, list[RunScore]] = defaultdict(list)
    try:
        for case in cases(suite):
            score = run_case(case, detectors, abstain_threshold)
            scores[case.fault.scenario_id].append(score)
            session.add(
                BenchmarkCaseResult(
                    benchmark_id=benchmark_id,
                    scenario_id=case.fault.scenario_id,
                    topology_key=case.topology.key,
                    target_component_key=case.fault.target_key,
                    severity=case.fault.severity.value,
                    seed=case.seed,
                    detector_version=detector_version,
                    agent_version=AGENT_DEMO_VERSION,
                    metrics=asdict(score),
                )
            )
            # One by one: the number of stored cases is the progress people see.
            session.commit()
        overall, per_scenario = summarize_scenarios(scores)
        benchmark.aggregate_metrics = {
            "overall": asdict(overall),
            "scenarios": {name: asdict(summary) for name, summary in per_scenario.items()},
        }
        configuration = benchmark.configuration
        trained = iforest.trained_models(detectors.iforest).training_data_hash
        described = configuration["detectors"]
        described = {
            **described,
            iforest.NAME: {**described[iforest.NAME], "training_data_hash": trained},
        }
        # A new dictionary: changes inside a JSON column go unnoticed.
        benchmark.configuration = {**configuration, "detectors": described}
        benchmark.status = JobStatus.COMPLETED.value
    except Exception:
        logger.exception("benchmark failed", extra={"benchmark_id": str(benchmark_id)})
        session.rollback()
        benchmark.status = JobStatus.FAILED.value
        benchmark.error = "The benchmark failed unexpectedly."
    benchmark.completed_at = datetime.now(UTC)
    session.commit()
    logger.info(
        "benchmark finished",
        extra={
            "benchmark_id": str(benchmark_id),
            "status": benchmark.status,
            "cases": sum(len(items) for items in scores.values()),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )


def list_benchmarks(
    session: Session, *, limit: int, offset: int
) -> tuple[list[BenchmarkView], int]:
    """The showcase first (it is what a first visitor should see), then newest first."""
    total = session.scalar(select(func.count()).select_from(BenchmarkRun))
    rows = session.execute(
        select(BenchmarkRun, _case_count())
        .order_by(BenchmarkRun.is_showcase.desc(), BenchmarkRun.created_at.desc(), BenchmarkRun.id)
        .limit(limit)
        .offset(offset)
    )
    return [BenchmarkView(*row) for row in rows], total or 0


def get_benchmark(session: Session, benchmark_id: uuid.UUID) -> BenchmarkView:
    row = session.execute(
        select(BenchmarkRun, _case_count()).where(BenchmarkRun.id == benchmark_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Benchmark not found.", code="benchmark_not_found")
    return BenchmarkView(*row)


def list_cases(session: Session, benchmark_id: uuid.UUID) -> Sequence[BenchmarkCaseResult]:
    return session.scalars(
        select(BenchmarkCaseResult)
        .where(BenchmarkCaseResult.benchmark_id == benchmark_id)
        .order_by(
            BenchmarkCaseResult.scenario_id,
            BenchmarkCaseResult.topology_key,
            BenchmarkCaseResult.seed,
        )
    ).all()


def compare(session: Session, benchmark_id: uuid.UUID, against_id: uuid.UUID | None) -> Comparison:
    """`against_id` defaults to the newest other baseline of the same suite."""
    view = get_benchmark(session, benchmark_id)
    benchmark = view.benchmark
    if against_id is None:
        against_id = session.scalar(
            select(BenchmarkRun.id)
            .where(
                BenchmarkRun.is_baseline,
                BenchmarkRun.status == JobStatus.COMPLETED.value,
                BenchmarkRun.scenario_suite_version == benchmark.scenario_suite_version,
                BenchmarkRun.id != benchmark.id,
            )
            .order_by(BenchmarkRun.created_at.desc())
            .limit(1)
        )
        if against_id is None:
            raise NotFoundError("This suite has no other baseline.", code="baseline_not_found")
    against_view = get_benchmark(session, against_id)
    against = against_view.benchmark
    for item in (benchmark, against):
        if item.aggregate_metrics is None:
            raise AppError(
                "Only completed benchmarks can be compared.",
                code="benchmark_not_completed",
                status_code=409,
            )
    comparable = _yardstick(benchmark) == _yardstick(against)
    return Comparison(
        benchmark=view,
        against=against_view,
        comparable=comparable,
        changes=comparison.compare(
            against.aggregate_metrics["overall"],
            benchmark.aggregate_metrics["overall"],
            comparable=comparable,
        ),
    )


def _yardstick(benchmark: BenchmarkRun) -> tuple[str, str]:
    """Scores mean the same only for the same cases and the same scoring rules."""
    return benchmark.scenario_suite_version, benchmark.configuration["scoring_version"]


def _case_count():
    return (
        select(func.count())
        .where(BenchmarkCaseResult.benchmark_id == BenchmarkRun.id)
        .correlate(BenchmarkRun)
        .scalar_subquery()
    )
