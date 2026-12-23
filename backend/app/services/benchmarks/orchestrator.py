"""Runs one benchmark case in memory, from simulation to score. Nothing is stored here.

This is the only place that holds the truth and the observers' results side by side, so watch what
goes where: detection, grouping, and investigation receive telemetry and topology, nothing else.
"""

from collections.abc import Sequence

from app.services.benchmarks.suites import Case
from app.services.detection.engine import DetectorConfig, detect
from app.services.detection.types import Detection
from app.services.evaluation.scoring import InvestigatedIncident, RunScore, score_run
from app.services.faults.injector import inject
from app.services.incidents.grouping import group_detections
from app.services.incidents.service import display_id
from app.services.investigation.context import (
    InvestigationContext,
    ObservedComponent,
    ObservedDetection,
    build,
    relevant_components,
)
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.simulation.generator import SimTopology, Telemetry, generate_normal
from app.services.simulation.telemetry import RUN_EPOCH

INTERVAL_SECONDS = 60


def run_case(case: Case, config: DetectorConfig, abstain_threshold: float) -> RunScore:
    # Here and not at the top: LangGraph would slow down every start of the backend.
    from app.services.investigation.graph import investigate

    normal = generate_normal(case.topology, case.seed, case.points)
    injection = inject(normal, case.topology, case.fault, case.seed)
    telemetry = injection.telemetry

    types = {c.key: c.component_type for c in case.topology.components}
    detections = detect(telemetry, types, config)
    incidents = []
    for number, group in enumerate(group_detections(detections, case.topology.graph), start=1):
        context = observe(display_id(number), group, telemetry, case.topology)
        state = investigate(
            lambda context=context: context, DemoInvestigationProvider(), abstain_threshold
        )
        incidents.append(InvestigatedIncident(context, state["diagnosis"].model_dump(mode="json")))

    return score_run(
        incidents,
        telemetry,
        fault=case.fault,
        truth=injection.truth,
        points=case.points,
        interval_seconds=INTERVAL_SECONDS,
    )


def observe(
    incident_id: str,
    detections: Sequence[Detection],
    telemetry: Telemetry,
    topology: SimTopology,
) -> InvestigationContext:
    """The context that `investigation.context.load` would read from the database."""
    graph = topology.graph
    types = {c.key: c.component_type for c in topology.components}
    wanted = relevant_components({d.component_key for d in detections}, types, graph)
    return build(
        incident_id,
        [
            ObservedDetection(
                component_key=d.component_key,
                metrics=tuple(f.metric for f in d.features) or (d.metric,),
                detector=d.detector,
                start=d.start,
                end=d.end,
            )
            for d in detections
        ],
        {key: values for key, values in telemetry.items() if key[0] in wanted},
        components=[
            ObservedComponent(key=c.key, component_type=c.component_type, link_type=c.link_type)
            for c in topology.components
        ],
        edges=[(a, b) for a in types for b, hops in graph.downstream(a).items() if hops == 1],
        series_start=RUN_EPOCH,
        interval_seconds=INTERVAL_SECONDS,
    )
