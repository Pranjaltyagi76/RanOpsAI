"""Benchmark runs and their comparison."""

import uuid

from fastapi import APIRouter, Request, status

from app.api.deps import AppSettings, DbSession, Jobs
from app.core.rate_limit import BENCHMARK_LIMIT, limiter
from app.schemas.benchmark import (
    BenchmarkCaseResponse,
    BenchmarkDetailResponse,
    BenchmarkResponse,
    BenchmarkStartRequest,
    ComparisonResponse,
    MetricChangeResponse,
    SuiteListResponse,
    SuiteResponse,
)
from app.schemas.common import Limit, Offset, Page
from app.services.benchmarks import service
from app.services.detection.engine import DetectorConfig
from app.services.detection.stat import StatConfig

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


@router.get("/suites", response_model=SuiteListResponse)
def list_suites() -> SuiteListResponse:
    return SuiteListResponse(
        items=[
            SuiteResponse(
                name=suite.name,
                cases=suite.size,
                scenario_ids=list(suite.scenario_ids),
                topology_keys=[blueprint.key for blueprint in suite.blueprints],
                seeds=list(suite.seeds),
            )
            for suite in service.list_suites()
        ]
    )


@router.post("", response_model=BenchmarkResponse, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(BENCHMARK_LIMIT)
def start_benchmark(
    request: Request,
    body: BenchmarkStartRequest,
    session: DbSession,
    settings: AppSettings,
    jobs: Jobs,
) -> BenchmarkResponse:
    view = service.start_benchmark(
        session,
        jobs,
        suite_name=body.suite,
        detectors=DetectorConfig(
            stat=StatConfig(threshold=body.threshold, persistence=body.persistence)
        ),
        abstain_threshold=settings.abstain_threshold,
        commit=settings.render_git_commit,
    )
    return BenchmarkResponse(**_fields(view))


@router.get("", response_model=Page[BenchmarkResponse])
def list_benchmarks(session: DbSession, limit: Limit = 20, offset: Offset = 0) -> Page:
    views, total = service.list_benchmarks(session, limit=limit, offset=offset)
    items = [BenchmarkResponse(**_fields(view)) for view in views]
    return Page[BenchmarkResponse](items=items, total=total, limit=limit, offset=offset)


@router.get("/{benchmark_id}", response_model=BenchmarkDetailResponse)
def get_benchmark(benchmark_id: uuid.UUID, session: DbSession) -> BenchmarkDetailResponse:
    view = service.get_benchmark(session, benchmark_id)
    configuration = view.benchmark.configuration
    summaries = (view.benchmark.aggregate_metrics or {}).get("scenarios", {})
    return BenchmarkDetailResponse(
        **_fields(view),
        configuration=configuration,
        # In the order of the suite: PostgreSQL sorts the keys of a JSON object in its own way.
        scenarios={
            name: summaries[name] for name in configuration["scenarios"] if name in summaries
        },
        cases=[
            BenchmarkCaseResponse(
                scenario_id=case.scenario_id,
                topology_key=case.topology_key,
                target_component_key=case.target_component_key,
                severity=case.severity,
                seed=case.seed,
                scores=case.metrics,
            )
            for case in service.list_cases(session, benchmark_id)
        ],
    )


@router.get("/{benchmark_id}/compare", response_model=ComparisonResponse)
def compare_benchmarks(
    benchmark_id: uuid.UUID, session: DbSession, against: uuid.UUID | None = None
) -> ComparisonResponse:
    """`against` defaults to the newest other baseline of the same suite."""
    result = service.compare(session, benchmark_id, against)
    return ComparisonResponse(
        benchmark=BenchmarkResponse(**_fields(result.benchmark)),
        against=BenchmarkResponse(**_fields(result.against)),
        comparable=result.comparable,
        changes=[MetricChangeResponse.model_validate(change) for change in result.changes],
    )


def _fields(view: service.BenchmarkView) -> dict:
    benchmark = view.benchmark
    return {
        "id": benchmark.id,
        "name": benchmark.name,
        "suite": benchmark.scenario_suite_version,
        "status": benchmark.status,
        "error": benchmark.error,
        "is_baseline": benchmark.is_baseline,
        "is_showcase": benchmark.is_showcase,
        "completed_cases": view.completed_cases,
        "total_cases": benchmark.configuration["cases"],
        "created_at": benchmark.created_at,
        "completed_at": benchmark.completed_at,
        "summary": (benchmark.aggregate_metrics or {}).get("overall"),
    }
