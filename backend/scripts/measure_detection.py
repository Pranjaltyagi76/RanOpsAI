"""Measure detection quality on the slice-v1 cases, in memory (context/benchmark.md).

    python -m scripts.measure_detection
    python -m scripts.measure_detection --first-seed 101   # same cases with seeds nobody tuned on

Adds the same number of runs without any injection as a second kind of normal control.
"""

import argparse
from collections import defaultdict
from dataclasses import replace
from statistics import mean

from app.services.benchmarks.suites import SLICE_V1, cases
from app.services.detection.engine import DEFAULT_CONFIG, detect
from app.services.evaluation.detection_metrics import CaseResult, aggregate, score_case
from app.services.faults.injector import inject
from app.services.incidents.grouping import group_detections
from app.services.simulation.generator import generate_normal


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-seed", type=int, default=SLICE_V1.seeds.start)
    first_seed = parser.parse_args().first_seed
    seeds = range(first_seed, first_seed + len(SLICE_V1.seeds))
    suite = replace(SLICE_V1, seeds=seeds)
    print(f"cases of {suite.name} with seeds {seeds.start}-{seeds.stop - 1}")
    for name, settings in DEFAULT_CONFIG.describe().items():
        print(f"{name}: {settings}")

    results: dict[tuple[str, str], list[CaseResult]] = defaultdict(list)
    groups: dict[str, list[int]] = defaultdict(list)
    for case in cases(suite):
        normal = generate_normal(case.topology, case.seed, case.points)
        injection = inject(normal, case.topology, case.fault, case.seed)
        runs = {case.fault.scenario_id: (injection.telemetry, injection.truth.affected_components)}
        if case.fault.scenario_id == "normal_variation":
            runs["nothing injected"] = (normal, ())

        components = {c.key: c.component_type for c in case.topology.components}
        for scenario, (telemetry, affected) in runs.items():
            found = detect(telemetry, components)
            groups[scenario].append(len(group_detections(found, case.topology.graph)))
            for detector in ("all", "stat", "iforest", "gap", "drift"):
                result = score_case(
                    [d for d in found if detector in ("all", d.detector)],
                    affected=affected,
                    fault_start=case.fault.start,
                    fault_end=case.fault.end,
                    series_count=len(telemetry),
                    points=case.points,
                )
                results[detector, scenario].append(result)
                if scenario != "nothing injected":
                    results[detector, suite.name].append(result)

    print(
        f"\n{'detector':9}{'cases':22}{'TP':>5}{'FP':>5}{'FN':>4}{'prec':>7}{'recall':>8}"
        f"{'F1':>7}{'FP/100sh':>10}{'delay':>7}{'alerts':>8}"
    )
    for (detector, scenario), items in results.items():
        m = aggregate(items)
        cells = (m.precision, m.recall, m.f1, m.false_positives_per_100_series_hours)
        text = ["-" if c is None else f"{c:.3f}" for c in cells]
        delay = "-" if m.median_delay_points is None else f"{m.median_delay_points:g}"
        print(
            f"{detector:9}{scenario:22}{m.true_positives:5}{m.false_positives:5}"
            f"{m.false_negatives:4}{text[0]:>7}{text[1]:>8}{text[2]:>7}{text[3]:>10}"
            f"{delay:>7}{m.detections_per_run:8.1f}"
        )
    print("\ngroups per run (mean, max):")
    for scenario, counts in groups.items():
        print(f"  {scenario:22}{mean(counts):5.1f}{max(counts):4}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
