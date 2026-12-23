"""Collects what a report shows. Reads only, and through the services that own the data."""

import uuid

from sqlalchemy.orm import Session

from app.core.enums import JobStatus
from app.core.errors import AppError, NotFoundError
from app.core.metrics import METRICS
from app.core.versions import APP_VERSION
from app.services.benchmarks import service as benchmarks
from app.services.benchmarks.comparison import METRICS as SCORES
from app.services.detection import service as detection
from app.services.detection.catalogue import list_detectors
from app.services.evaluation import service as evaluation
from app.services.incidents import service as incidents
from app.services.incidents.service import IncidentView
from app.services.investigation.diagnosis import Diagnosis
from app.services.reports import charts
from app.services.reports.rendering import render
from app.services.simulation import telemetry
from app.services.topology import service as topology_service

MAX_DETECTIONS = 100
MAX_CHARTS = 4


def incident_report(session: Session, incident_id: uuid.UUID) -> str:
    view = incidents.get_incident(session, incident_id)
    diagnosis = view.investigation and Diagnosis.model_validate(view.investigation.diagnosis)
    rows, total = detection.list_detections(
        session,
        view.run,
        component_id=None,
        incident_id=incident_id,
        detector=None,
        limit=MAX_DETECTIONS,
        offset=0,
    )
    return render(
        "incident.html",
        app_version=APP_VERSION,
        display_id=incidents.display_id(view.incident.number),
        incident=view.incident,
        run=view.run,
        topology=view.topology,
        components=view.components,
        investigation=view.investigation,
        diagnosis=diagnosis,
        charts=_evidence_charts(session, view, diagnosis) if diagnosis else [],
        detections=[
            {
                "component": component.component_key,
                "metric": METRICS[d.metric_name].label
                if d.metric_name in METRICS
                else "All metrics together",
                "detector": d.detector_name,
                "severity": d.evidence["severity"],
                "explanation": d.evidence["explanation"],
                "started_at": telemetry.time_at(view.run, d.window_start),
                "ended_at": telemetry.time_at(view.run, d.window_end),
            }
            for d, component, _ in rows
        ],
        detection_count=total,
        detector_labels={d.name: d.label for d in list_detectors()},
        evaluation=_evaluation(session, view),
    )


def benchmark_report(session: Session, benchmark_id: uuid.UUID) -> str:
    benchmark = benchmarks.get_benchmark(session, benchmark_id).benchmark
    if benchmark.status != JobStatus.COMPLETED:
        raise AppError(
            "Only completed benchmarks have a report.",
            code="benchmark_not_completed",
            status_code=409,
        )
    scenarios = benchmark.aggregate_metrics["scenarios"]
    return render(
        "benchmark.html",
        app_version=APP_VERSION,
        benchmark=benchmark,
        configuration=benchmark.configuration,
        detector_labels={d.name: d.label for d in list_detectors()},
        overall=benchmark.aggregate_metrics["overall"],
        # In the order of the suite, which a JSON column does not keep.
        scenarios=[
            (name, scenarios[name])
            for name in benchmark.configuration["scenarios"]
            if name in scenarios
        ],
        metrics=SCORES,
        comparison=_comparison(session, benchmark_id),
        cases=benchmarks.list_cases(session, benchmark_id),
    )


def _evaluation(session: Session, view: IncidentView) -> evaluation.Evaluation | None:
    """None until somebody has evaluated the run: only then may the truth be shown."""
    try:
        return evaluation.get_evaluation(session, view.run.id)
    except NotFoundError:
        return None


def _comparison(session: Session, benchmark_id: uuid.UUID) -> benchmarks.Comparison | None:
    """With the baseline of the suite, if there is another one."""
    try:
        return benchmarks.compare(session, benchmark_id, None)
    except NotFoundError:
        return None


def _evidence_charts(
    session: Session, view: IncidentView, diagnosis: Diagnosis
) -> list[charts.Chart]:
    components = topology_service.get_topology(session, view.topology.id).components.values()
    ids = {c.component_key: c.id for c in components}
    drawn = []
    for evidence in diagnosis.evidence[:MAX_CHARTS]:
        [series] = telemetry.read(
            session,
            view.run,
            component_id=ids[evidence.component_key],
            metric=evidence.metric,
            start=None,
            end=None,
            max_points=360,
        ).series
        title = f"{evidence.component_key}: {evidence.metric_label}"
        drawn.append(
            charts.draw(
                title,
                series,
                evidence.baseline_value,
                view.incident.started_at,
                view.incident.ended_at,
            )
        )
    return drawn
