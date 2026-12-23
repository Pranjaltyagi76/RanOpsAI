import pytest

from app.core.enums import FaultSeverity, IncidentSeverity
from app.core.seeds import BENCHMARK_SEEDS
from app.services.benchmarks.suites import SLICE_V1, cases
from app.services.detection.engine import detect
from app.services.detection.types import Detection
from app.services.evaluation.detection_metrics import aggregate, score_case
from app.services.faults.injector import inject
from app.services.incidents.grouping import group_detections
from app.services.simulation.generator import generate_normal
from tests.test_generator import MEDIUM


def _found(component: str, start: int, end: int, metric: str = "latency_ms") -> Detection:
    return Detection(
        component, metric, "stat", "stat-1.0.0", start, end, 5, 4, IncidentSeverity.LOW, ""
    )


def _groups(*detections: Detection) -> list[set[str]]:
    groups = group_detections(detections, MEDIUM.graph)
    return [{d.component_key for d in group} for group in groups]


def test_one_group_for_a_component_with_several_metrics() -> None:
    assert _groups(_found("CELL-01", 10, 20), _found("CELL-01", 12, 30, "sinr_db")) == [{"CELL-01"}]


@pytest.mark.parametrize(("start", "groups"), [(25, 1), (26, 2)])
def test_windows_may_be_five_points_apart(start: int, groups: int) -> None:
    assert len(_groups(_found("CELL-01", 10, 20), _found("CELL-01", start, 40))) == groups


def test_an_early_long_window_still_reaches_a_later_one() -> None:
    long, short, late = (
        _found("CELL-01", 10, 100),
        _found("CELL-01", 12, 14),
        _found("CELL-01", 90, 95),
    )

    assert len(_groups(long, short, late)) == 1


def test_components_must_be_near_or_depend_on_each_other() -> None:
    def related(a: str, b: str) -> bool:
        return len(_groups(_found(a, 10, 20), _found(b, 10, 20))) == 1

    assert related("CELL-01", "UEG-01")  # next to each other
    assert related("LINK-BH-01", "UEG-04")  # far apart, but the users depend on the link
    assert related("UEG-04", "LINK-BH-01")
    assert related("LINK-FH-01", "LINK-FH-02")  # both hang off DU-01
    assert not related("CELL-01", "CELL-02")
    assert not related("CELL-01", "UEG-03")


def test_a_common_cause_joins_otherwise_unrelated_components() -> None:
    users = [_found("UEG-01", 11, 20), _found("UEG-04", 11, 20)]
    assert len(_groups(*users)) == 2
    assert _groups(*users, _found("LINK-BH-01", 10, 20)) == [{"LINK-BH-01", "UEG-01", "UEG-04"}]


def _score(*detections: Detection, affected: tuple[str, ...] = ("CELL-01", "UEG-01")):
    return score_case(
        detections,
        affected=affected,
        fault_start=180,
        fault_end=240,
        series_count=100,
        points=360,
    )


def test_matching_rules() -> None:
    result = _score(
        _found("CELL-01", 183, 190),  # hit
        _found("UEG-01", 250, 260),  # hit: starts on the last tolerated point
        _found("UEG-01", 251, 260),  # too late
        _found("CELL-01", 170, 179),  # over before the fault
        _found("CELL-02", 183, 190),  # wrong component
    )

    assert (result.true_positives, result.false_positives, result.delay_points) == (2, 3, 3)
    assert result.series_hours == 600


def test_a_detection_that_began_before_the_fault_has_no_negative_delay() -> None:
    assert _score(_found("CELL-01", 170, 185)).delay_points == 0


def test_metrics_of_hand_made_cases() -> None:
    metrics = aggregate(
        [
            _score(_found("CELL-01", 182, 190), _found("CELL-02", 1, 5)),
            _score(_found("CELL-01", 186, 190), _found("UEG-01", 190, 195)),
            _score(),  # missed fault
            _score(_found("RU-01", 5, 9), affected=()),  # normal run with one false alarm
            _score(affected=()),
        ]
    )

    assert (metrics.fault_runs, metrics.normal_runs, metrics.false_negatives) == (3, 2, 1)
    assert (metrics.true_positives, metrics.false_positives) == (3, 2)
    assert metrics.precision == pytest.approx(3 / 5)
    assert metrics.recall == pytest.approx(2 / 3)
    assert metrics.f1 == pytest.approx(2 * 0.6 * (2 / 3) / (0.6 + 2 / 3))
    # One false alarm in 2 x 600 series-hours; the one in a fault run does not count here.
    assert metrics.false_positives_per_100_series_hours == pytest.approx(1 / 12)
    assert metrics.median_delay_points == 4
    assert metrics.detections_per_run == 1


def test_undefined_metrics_are_none_instead_of_zero() -> None:
    metrics = aggregate([_score(affected=())])

    assert metrics.precision is metrics.recall is metrics.f1 is None
    assert metrics.false_positives_per_100_series_hours == 0


def test_slice_suite_covers_everything_with_benchmark_seeds() -> None:
    all_cases = list(cases(SLICE_V1))

    assert len(all_cases) == 30
    assert {case.fault.severity for case in all_cases} == set(FaultSeverity)
    assert {case.seed for case in all_cases} <= set(BENCHMARK_SEEDS)
    links = [
        c.fault.target_key
        for c in all_cases
        if c.fault.scenario_id == "backhaul_degradation" and c.topology.key == "demo-medium"
    ]
    assert links == ["LINK-BH-01", "LINK-MH-01", "LINK-MH-02", "LINK-BH-01", "LINK-MH-01"]


def test_every_fault_of_the_small_topology_is_detected() -> None:
    for case in cases(SLICE_V1):
        if case.topology.key != "demo-small" or case.fault.scenario_id == "normal_variation":
            continue
        normal = generate_normal(case.topology, case.seed, case.points)
        injection = inject(normal, case.topology, case.fault, case.seed)
        components = {c.key: c.component_type for c in case.topology.components}

        result = score_case(
            detect(injection.telemetry, components),
            affected=injection.truth.affected_components,
            fault_start=case.fault.start,
            fault_end=case.fault.end,
            series_count=len(normal),
            points=case.points,
        )

        assert result.true_positives > 0, case.fault
        assert result.delay_points <= 5, case.fault
