"""Check diagnoses on the slice-v1 cases, in memory. Phase 7 adds the full scoring.

    python -m scripts.measure_investigation
    python -m scripts.measure_investigation --first-seed 101   # seeds nobody tuned on

Prints every incident whose diagnosis is wrong or unsure, then totals per scenario.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import replace

from app.core.config import Settings
from app.services.benchmarks.suites import SLICE_V1, Case, cases
from app.services.detection.engine import detect
from app.services.detection.types import Detection
from app.services.faults.injector import inject
from app.services.incidents.grouping import group_detections
from app.services.investigation.context import (
    InvestigationContext,
    ObservedComponent,
    ObservedDetection,
    build,
    relevant_components,
)
from app.services.investigation.graph import investigate
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.simulation.generator import Telemetry, generate_normal
from app.services.simulation.telemetry import RUN_EPOCH


def context_of(case: Case, telemetry: Telemetry, incident: list[Detection]) -> InvestigationContext:
    """What the database reader would build for this incident."""
    graph = case.topology.graph
    types = {c.key: c.component_type for c in case.topology.components}
    wanted = relevant_components({d.component_key for d in incident}, types, graph)
    return build(
        "INC-0001",
        [
            ObservedDetection(
                component_key=d.component_key,
                metrics=tuple(f.metric for f in d.features) or (d.metric,),
                detector=d.detector,
                start=d.start,
                end=d.end,
            )
            for d in incident
        ],
        {key: values for key, values in telemetry.items() if key[0] in wanted},
        components=[
            ObservedComponent(key=c.key, component_type=c.component_type, link_type=c.link_type)
            for c in case.topology.components
        ],
        edges=[(a, b) for a in types for b, hops in graph.downstream(a).items() if hops == 1],
        series_start=RUN_EPOCH,
        interval_seconds=60,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-seed", type=int, default=SLICE_V1.seeds.start)
    parser.add_argument("--seeds", type=int, default=len(SLICE_V1.seeds))
    args = parser.parse_args()
    seeds = range(args.first_seed, args.first_seed + args.seeds)
    threshold = Settings(_env_file=None).abstain_threshold

    totals: dict[str, Counter[str]] = defaultdict(Counter)
    for case in cases(replace(SLICE_V1, seeds=seeds)):
        fault = case.fault
        normal = generate_normal(case.topology, case.seed, case.points)
        injection = inject(normal, case.topology, fault, case.seed)
        truth = injection.truth
        types = {c.key: c.component_type for c in case.topology.components}
        found = detect(injection.telemetry, types)
        for incident in group_detections(found, case.topology.graph):
            context = context_of(case, injection.telemetry, incident)
            result = investigate(
                lambda context=context: context, DemoInvestigationProvider(), threshold
            )["diagnosis"]
            # An incident outside the fault, in time or place, has no cause to find.
            real = context.incident.component_keys & set(truth.affected_components) and (
                fault.start <= context.incident.end and context.incident.start < fault.end
            )
            expected = (truth.root_cause, fault.target_key) if real else ("no_fault", None)
            correct = (result.primary_hypothesis, result.root_component) == expected
            outcome = "unsure" if result.abstained else "right" if correct else "wrong"
            scenario = fault.scenario_id if real else f"false alarm in {fault.scenario_id}"
            totals[scenario][outcome] += 1
            if outcome != "right":
                print(
                    f"{outcome}: {scenario} {fault.severity} on {fault.target_key}, "
                    f"{case.topology.key} seed {case.seed}, points {context.incident.start}-"
                    f"{context.incident.end}: {result.headline} ({result.confidence:.2f})"
                )
    print(f"\n{'incidents of':42}{'right':>7}{'wrong':>7}{'unsure':>8}")
    for scenario, counts in totals.items():
        print(f"{scenario:42}{counts['right']:7}{counts['wrong']:7}{counts['unsure']:8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
