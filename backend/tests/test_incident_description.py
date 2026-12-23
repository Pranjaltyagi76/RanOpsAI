import dataclasses

import pytest

from app.core.enums import IncidentSeverity
from app.services.benchmarks.suites import FULL_V1, SLICE_V1, cases
from app.services.detection.engine import detect
from app.services.detection.types import MULTIVARIATE, Detection, Feature
from app.services.faults.injector import inject
from app.services.faults.scenarios import SCENARIOS
from app.services.faults.templates import TEMPLATES
from app.services.incidents import description
from app.services.incidents.grouping import group_detections
from app.services.simulation.generator import generate_normal
from tests.test_generator import MEDIUM

LOW, MEDIUM_SEVERITY, HIGH = list(IncidentSeverity)[:3]


def _found(
    component: str,
    metric: str = "latency_ms",
    *,
    start: int = 10,
    severity: IncidentSeverity = LOW,
    detector: str = "stat",
    score: float = 5,
    **more,
) -> Detection:
    return Detection(
        component, metric, detector, "1", start, start + 9, score, 4, severity, "Text.", **more
    )


def _title(*detections: Detection) -> str:
    return description.title(detections, MEDIUM.graph)


def test_title_counts_the_related_components() -> None:
    link, first, second = _found("LINK-BH-01"), _found("UEG-01"), _found("UEG-02")

    assert _title(link) == "Latency anomaly on LINK-BH-01"
    assert _title(link, first) == "Latency anomaly on LINK-BH-01 + 1 related component"
    assert _title(first, second, link) == "Latency anomaly on LINK-BH-01 + 2 related components"


def test_title_names_the_most_upstream_component_with_its_own_metric() -> None:
    cell = _found("CELL-01", "prb_utilization_pct", start=20)
    users = _found("UEG-01", severity=HIGH, score=50)

    assert _title(users, cell).startswith("PRB utilization anomaly on CELL-01")


def test_components_at_the_same_depth_are_ordered_by_first_detection() -> None:
    early, late = _found("CELL-02", start=10), _found("CELL-01", start=14)

    assert description.upstream_first([late, early], MEDIUM.graph) == ["CELL-02", "CELL-01"]


def test_dominant_metric_prefers_severity_then_statistical_score() -> None:
    weak = _found("CELL-01", "sinr_db", severity=MEDIUM_SEVERITY, score=9)
    gap = _found("CELL-01", "rsrp_dbm", severity=HIGH, detector="gap", score=40)
    strong = _found("CELL-01", "prb_utilization_pct", severity=HIGH, score=12)
    stronger = dataclasses.replace(strong, metric="traffic_load_mbps", score=15)

    assert description.dominant([weak, gap], "CELL-01") is gap
    assert description.dominant([weak, gap, strong, stronger], "CELL-01") is stronger


def test_multivariate_detection_lends_its_top_metric_only_when_alone() -> None:
    combined = _found(
        "CELL-01",
        MULTIVARIATE,
        severity=HIGH,
        detector="iforest",
        features=(Feature("sinr_db", 1, 15, -9), Feature("rsrp_dbm", -99, -88, -5)),
    )

    assert _title(combined) == "SINR anomaly on CELL-01"
    assert _title(combined, _found("CELL-01", "rsrp_dbm")) == "RSRP anomaly on CELL-01"


def test_severity_is_the_worst_one() -> None:
    found = [_found("CELL-01", severity=severity) for severity in (LOW, HIGH, MEDIUM_SEVERITY)]

    assert description.worst(found) == HIGH


def test_summary_counts_and_quotes_the_clearest_sign() -> None:
    text = description.summary([_found("LINK-BH-01"), _found("UEG-01", start=20)], MEDIUM.graph)

    assert text.startswith("2 detections on 2 components. Clearest sign on LINK-BH-01,")
    assert text.endswith("Text.")


@pytest.mark.parametrize("scenario_id", TEMPLATES)
def test_texts_never_name_a_scenario(scenario_id: str) -> None:
    secrets = [text.lower() for s in SCENARIOS for text in (s.id, s.name)]
    secrets += [template.root_cause.lower() for template in TEMPLATES.values()]
    texts = []
    suite = SLICE_V1 if scenario_id in SLICE_V1.scenario_ids else FULL_V1
    for case in cases(suite):
        if case.fault.scenario_id != scenario_id or case.topology.key != MEDIUM.key:
            continue
        normal = generate_normal(case.topology, case.seed, case.points)
        telemetry = inject(normal, case.topology, case.fault, case.seed).telemetry
        found = detect(telemetry, {c.key: c.component_type for c in case.topology.components})
        for group in group_detections(found, case.topology.graph):
            texts.append(description.title(group, case.topology.graph).lower())
            texts.append(description.summary(group, case.topology.graph).lower())

    assert texts
    assert not [(secret, text) for secret in secrets for text in texts if secret in text]
