import numpy as np
import pytest

from app.core.enums import ComponentType, FaultSeverity
from app.core.metrics import METRICS
from app.services.faults.injector import FaultConfig, Injection, inject
from app.services.faults.scenarios import SCENARIOS_BY_ID
from app.services.faults.templates import ATTENUATION, TEMPLATES
from app.services.simulation.generator import Telemetry, generate_normal, scaled_profile
from tests.test_generator import MEDIUM

SEED = 10_001
START, END = 180, 240
FULL = slice(START + 2, END)  # after the onset ramp

LOW, MEDIUM_SEVERITY, HIGH = FaultSeverity


@pytest.fixture(scope="module")
def normal() -> Telemetry:
    return generate_normal(MEDIUM, SEED, 360)


def _inject(
    normal: Telemetry,
    scenario: str,
    target: str,
    severity: FaultSeverity = MEDIUM_SEVERITY,
    seed: int = SEED,
) -> Injection:
    fault = FaultConfig(scenario, target, severity, START, END)
    return inject(normal, MEDIUM, fault, seed)


def _changed(normal: Telemetry, result: Injection) -> set[tuple[str, str]]:
    return {key for key in normal if not np.array_equal(normal[key], result.telemetry[key])}


ALL_FAULTS = [
    ("backhaul_degradation", "LINK-BH-01"),
    ("backhaul_degradation", "LINK-MH-02"),
    ("cell_congestion", "CELL-03"),
    ("ru_failure", "RU-02"),
    ("handover_failure_spike", "CELL-01"),
    ("radio_interference", "CELL-04"),
    ("traffic_surge", "UEG-02"),
    ("du_saturation", "DU-02"),
    ("cell_outage", "CELL-03"),
    ("kpi_drift", "CELL-02"),
]


def _shift(normal: Telemetry, result: Injection, key: tuple[str, str]) -> float:
    """Mean change at full strength; infinite where nothing is reported any more."""
    shift = float((result.telemetry[key][FULL] - normal[key][FULL]).mean())
    return float("inf") if np.isnan(shift) else shift


@pytest.mark.parametrize("severity", list(FaultSeverity))
@pytest.mark.parametrize(("scenario", "target"), ALL_FAULTS)
def test_truth_lists_exactly_the_series_that_changed(
    normal: Telemetry, scenario: str, target: str, severity: FaultSeverity
) -> None:
    result = _inject(normal, scenario, target, severity)

    symptoms = {(s["component_key"], s["metric"]): s["direction"] for s in result.truth.symptoms}
    assert _changed(normal, result) == set(symptoms)
    assert set(result.truth.affected_components) == {component for component, _ in symptoms}
    assert result.truth.affected_components[0] == target
    for key, direction in symptoms.items():
        shift = _shift(normal, result, key)
        if direction == "missing":
            assert np.isnan(result.telemetry[key][START:END]).all(), key
        else:
            assert (shift > 0) == (direction == "up"), key


@pytest.mark.parametrize(("scenario", "target"), [*ALL_FAULTS, ("normal_variation", "CELL-01")])
def test_only_the_fault_window_changes_and_the_input_is_kept(
    normal: Telemetry, scenario: str, target: str
) -> None:
    before = {key: values.tobytes() for key, values in normal.items()}

    result = _inject(normal, scenario, target, HIGH)

    assert {key: values.tobytes() for key, values in normal.items()} == before
    for (component, metric), values in result.telemetry.items():
        original = normal[component, metric]
        assert values.dtype == np.float32
        assert np.array_equal(values[:START], original[:START])
        assert np.array_equal(values[END:], original[END:])
        limits = METRICS[metric]
        assert limits.minimum <= np.nanmin(values) <= np.nanmax(values) <= limits.maximum


def test_backhaul_degradation_reaches_every_ue_group_attenuated(normal: Telemetry) -> None:
    result = _inject(normal, "backhaul_degradation", "LINK-BH-01")

    def shift(component: str, metric: str) -> float:
        key = (component, metric)
        return float((result.telemetry[key][FULL] - normal[key][FULL]).mean())

    ue_groups = [c.key for c in MEDIUM.components if c.component_type == ComponentType.UE_GROUP]
    assert result.truth.root_cause == "transport_link_degradation"
    assert set(result.truth.affected_components) == {"LINK-BH-01", *ue_groups}
    assert shift("LINK-BH-01", "latency_ms") == pytest.approx(80, rel=1e-3)
    assert shift("LINK-BH-01", "packet_loss_pct") == pytest.approx(2, rel=1e-3)
    for ue_group in ue_groups:
        assert shift(ue_group, "latency_ms") == pytest.approx(80 * ATTENUATION, rel=1e-3)
        assert shift(ue_group, "packet_loss_pct") == pytest.approx(2 * ATTENUATION, rel=1e-3)
        key = (ue_group, "throughput_mbps")
        ratio = result.telemetry[key][FULL] / normal[key][FULL]
        np.testing.assert_allclose(ratio, 0.85, rtol=1e-4)


def test_midhaul_degradation_only_reaches_its_own_branch(normal: Telemetry) -> None:
    result = _inject(normal, "backhaul_degradation", "LINK-MH-02")

    assert set(result.truth.affected_components) == {"LINK-MH-02", "UEG-03", "UEG-04"}


def test_cell_congestion_fills_the_cell_and_slows_its_users(normal: Telemetry) -> None:
    result = _inject(normal, "cell_congestion", "CELL-03")

    def ratio(key: tuple[str, str]) -> np.ndarray:
        return result.telemetry[key][FULL] / normal[key][FULL]

    assert set(result.truth.affected_components) == {"CELL-03", "UEG-03"}
    prb = result.telemetry["CELL-03", "prb_utilization_pct"][FULL]
    assert float(prb.mean()) == pytest.approx(92, abs=1.5)
    assert prb.std() > 0.5  # still noisy, not a flat line
    np.testing.assert_allclose(ratio(("CELL-03", "traffic_load_mbps")), 1.6, rtol=1e-4)
    np.testing.assert_allclose(ratio(("UEG-03", "throughput_mbps")), 0.75, rtol=1e-4)


@pytest.mark.parametrize(
    ("scenario", "target"), [fault for fault in ALL_FAULTS if fault[0] != "cell_outage"]
)
def test_higher_severity_changes_every_symptom_more(
    normal: Telemetry, scenario: str, target: str
) -> None:
    shifts = [
        {key: abs(_shift(normal, result, key)) for key in _changed(normal, result)}
        for result in (_inject(normal, scenario, target, s) for s in FaultSeverity)
    ]

    for key in shifts[0]:
        assert shifts[0][key] < shifts[1][key] < shifts[2][key], key


def test_onset_ramps_over_three_points(normal: Telemetry) -> None:
    key = ("LINK-BH-01", "latency_ms")
    result = _inject(normal, "backhaul_degradation", "LINK-BH-01")

    shift = result.telemetry[key][START : START + 4] - normal[key][START : START + 4]

    np.testing.assert_allclose(shift, [80 / 3, 160 / 3, 80, 80], rtol=1e-3)


def test_a_step_is_complete_at_once_and_a_drift_grows_until_the_end(normal: Telemetry) -> None:
    outage = _inject(normal, "cell_outage", "CELL-01", HIGH)
    assert not outage.telemetry["CELL-01", "availability"][START:END].any()

    drift = _inject(normal, "kpi_drift", "LINK-BH-01", HIGH)
    (key,) = _changed(normal, drift)
    shift = np.abs(drift.telemetry[key].astype(float) - normal[key])[START:END]
    sigma = scaled_profile(MEDIUM, MEDIUM.component(key[0]), key[1]).sigma
    np.testing.assert_allclose(shift, np.linspace(1 / 60, 1, 60) * 12 * sigma, rtol=0.02)


def test_a_failed_cell_sends_its_users_to_the_other_cells_of_its_du(normal: Telemetry) -> None:
    result = _inject(normal, "cell_outage", "CELL-01", HIGH)

    assert set(result.truth.affected_components) == {"CELL-01", "UEG-01", "CELL-02"}
    assert not result.telemetry["UEG-01", "active_ues"][START:END].any()
    key = ("CELL-02", "traffic_load_mbps")
    np.testing.assert_allclose(result.telemetry[key][FULL] / normal[key][FULL], 1.2, rtol=1e-3)


def test_a_traffic_surge_climbs_to_the_cell_and_the_du(normal: Telemetry) -> None:
    result = _inject(normal, "traffic_surge", "UEG-02")

    assert set(result.truth.affected_components) == {"UEG-02", "CELL-02", "DU-01"}
    # Everybody is still served.
    assert not {m for _, m in _changed(normal, result)} & {"throughput_mbps", "availability"}


def test_a_dead_radio_unit_stops_reporting(normal: Telemetry) -> None:
    result = _inject(normal, "ru_failure", "RU-01", HIGH)

    assert set(result.truth.affected_components) == {"RU-01", "CELL-01", "UEG-01"}
    assert np.isnan(result.telemetry["RU-01", "temperature_c"][START:END]).all()
    assert not result.telemetry["CELL-01", "throughput_mbps"][START:END].any()


def test_same_configuration_is_bit_identical(normal: Telemetry) -> None:
    for scenario, target in [*ALL_FAULTS, ("normal_variation", "UEG-01")]:
        first = _inject(normal, scenario, target)
        second = _inject(generate_normal(MEDIUM, SEED, 360), scenario, target)

        assert first.parameters == second.parameters
        assert first.truth == second.truth
        for key, values in first.telemetry.items():
            assert values.tobytes() == second.telemetry[key].tobytes(), key


def test_normal_variation_is_short_or_small_and_has_nothing_to_find(normal: Telemetry) -> None:
    kinds = set()
    for component in MEDIUM.components:
        for seed in range(SEED, SEED + 10):
            result = _inject(normal, "normal_variation", component.key, HIGH, seed)

            assert result.truth.root_cause == "no_fault"
            assert not (result.truth.affected_components or result.truth.symptoms)
            kind = result.parameters["variation"]
            kinds.add(kind)
            for key in _changed(normal, result):
                assert key[0] == component.key
                shift = np.abs(result.telemetry[key].astype(float) - normal[key])
                if kind == "spike":
                    sigma = scaled_profile(MEDIUM, component, key[1]).sigma
                    assert np.count_nonzero(shift) <= 4
                    assert shift.max() <= 4 * sigma + 1  # counts are rounded
                else:
                    assert (shift <= 0.2 * np.abs(normal[key]) + 1).all()
                    # Swells up and back down: next to nothing at either end.
                    edge = 0.02 * abs(float(normal[key][START])) + 1
                    assert shift[START] < edge > shift[END - 1]
    assert kinds == {"spike", "load_swell"}


def test_every_template_belongs_to_a_scenario_and_can_be_injected(normal: Telemetry) -> None:
    assert {scenario for scenario, _ in ALL_FAULTS} | {"normal_variation"} == set(TEMPLATES)
    for scenario_id, template in TEMPLATES.items():
        scenario = SCENARIOS_BY_ID[scenario_id]
        assert template.root_cause == scenario.fault_type
        for component in MEDIUM.components:
            if scenario.accepts(component.component_type, component.link_type):
                _inject(normal, scenario_id, component.key)
