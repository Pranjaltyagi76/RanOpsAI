"""The investigation itself, on small hand-made incidents."""

import subprocess
import sys

import numpy as np
import pytest
from pydantic import ValidationError

from app.core.metrics import METRICS_BY_COMPONENT_TYPE
from app.services.investigation.context import (
    InvestigationContext,
    ObservedComponent,
    ObservedDetection,
    build,
)
from app.services.investigation.diagnosis import Diagnosis
from app.services.investigation.graph import investigate
from app.services.investigation.providers import DemoInvestigationProvider
from app.services.investigation.summaries import summarize
from app.services.simulation.generator import SimTopology
from app.services.simulation.telemetry import RUN_EPOCH
from app.services.topology.blueprints import DEMO_MEDIUM
from tests.conftest import BACKEND_DIR

TOPOLOGY = SimTopology.from_blueprint(DEMO_MEDIUM)
START, END = 200, 259
LINK, CELL, USERS = "LINK-BH-01", "CELL-01", "UEG-01"
ALL_USERS = [f"UEG-0{n}" for n in range(1, 5)]
Changes = dict[tuple[str, str], float]

LINK_FAULT: Changes = {
    (LINK, "latency_ms"): 80,
    (LINK, "packet_loss_pct"): 60,
    **{(key, "latency_ms"): 70 for key in ALL_USERS},
}
CONGESTION: Changes = {
    (CELL, "traffic_load_mbps"): 80,
    (CELL, "prb_utilization_pct"): 90,
    (USERS, "throughput_mbps"): 30,
    (USERS, "latency_ms"): 70,
}


def _context(
    changes: Changes,
    detected: list[tuple[str, str]] | None = None,
    *,
    end: int = END,
    gap: tuple[str, str] | None = None,
) -> InvestigationContext:
    """Every series alternates between 49 and 51, except where it moves to a new level."""
    telemetry = {
        (c.key, metric): np.where(np.arange(360) % 2, 51.0, 49.0)
        for c in TOPOLOGY.components
        for metric in METRICS_BY_COMPONENT_TYPE[c.component_type]
    }
    for key, level in changes.items():
        telemetry[key][START : end + 1] += level - 50
    if gap:
        telemetry[gap][START : START + 30] = np.nan
    keys = [c.key for c in TOPOLOGY.components]
    return build(
        "INC-0007",
        [
            ObservedDetection(
                component_key=key, metrics=(metric,), detector="stat", start=START, end=end
            )
            for key, metric in detected or changes
        ],
        telemetry,
        components=[
            ObservedComponent(key=c.key, component_type=c.component_type, link_type=c.link_type)
            for c in TOPOLOGY.components
        ],
        edges=[
            (a, b) for a in keys for b, hops in TOPOLOGY.graph.downstream(a).items() if hops == 1
        ],
        series_start=RUN_EPOCH,
        interval_seconds=60,
    )


def _diagnose(context: InvestigationContext, threshold: float = 0.5) -> Diagnosis:
    return investigate(lambda: context, DemoInvestigationProvider(), threshold)["diagnosis"]


def test_a_transport_fault_is_traced_to_the_link() -> None:
    context = _context(LINK_FAULT)

    result = _diagnose(context)

    assert (result.primary_hypothesis, result.root_component) == (
        "transport_link_degradation",
        LINK,
    )
    assert result.headline == "Transport link degradation on LINK-BH-01"
    assert result.incident_id == "INC-0007"
    assert not result.abstained
    assert result.confidence == 1
    assert result.affected_components == [LINK, *ALL_USERS]
    assert "upstream of all 4 others" in result.topology_finding
    assert [c.check_id for c in result.recommended_checks] == [
        "transport.packet_loss",
        "transport.adjacent_latency",
    ]
    # It lies outside the simulated network, so no runbook can test it.
    assert result.alternative_hypotheses == ["upstream_congestion"]
    assert _diagnose(context) == result


def test_congestion_is_traced_to_the_cell() -> None:
    result = _diagnose(_context(CONGESTION))

    assert (result.primary_hypothesis, result.root_component) == ("cell_congestion", CELL)
    assert not result.abstained
    assert result.affected_components == [CELL, USERS]


def test_evidence_quotes_the_telemetry() -> None:
    context = _context(LINK_FAULT)
    series = {(s.component_key, s.metric): s.values for s in context.series}

    evidence = _diagnose(context).evidence

    assert {(e.component_key, e.metric) for e in evidence} == set(LINK_FAULT)
    for item in evidence:
        point = int((item.at - RUN_EPOCH).total_seconds() // 60)
        assert START <= point <= END
        assert item.observed_value == series[item.component_key, item.metric][point]
        assert item.baseline_value == 50
    assert evidence[0].observation == "Latency rose to 81 ms, usually 50 ms"


def test_a_brief_spike_is_no_fault() -> None:
    result = _diagnose(_context({(CELL, "traffic_load_mbps"): 90}, end=START + 3))

    assert result.primary_hypothesis == "no_fault"
    assert result.headline == "No fault detected"
    assert (result.root_component, result.affected_components) == (None, [])
    assert not result.abstained
    # It still shows what raised the alarm.
    assert [(e.component_key, e.observed_value) for e in result.evidence] == [(CELL, 91)]


def test_abstains_when_two_causes_fit_equally_well() -> None:
    result = _diagnose(_context(LINK_FAULT | CONGESTION))

    assert result.abstained
    assert "almost as well supported" in result.abstain_reason
    assert result.headline.startswith("Not sure. Best match: ")
    assert {h.hypothesis for h in result.hypotheses[:2]} == {
        "transport_link_degradation",
        "cell_congestion",
    }
    # Suggests checks that would settle it.
    assert {c.check_id.split(".")[0] for c in result.recommended_checks} == {"transport", "cell"}


def test_abstains_when_no_explanation_fits() -> None:
    # Hot equipment for an hour: no runbook knows it, yet it is no passing spike either.
    result = _diagnose(_context({("RU-01", "temperature_c"): 90, (USERS, "packet_loss_pct"): 90}))

    assert result.abstained
    assert "too weak" in result.abstain_reason
    assert result.confidence < 0.5


def test_gives_no_all_clear_while_a_fault_is_half_confirmed() -> None:
    overloaded = {k: v for k, v in CONGESTION.items() if k[0] == CELL}
    context = _context(overloaded, [(USERS, "active_ues")])
    short = context.model_copy(
        update={
            "incident": context.incident.model_copy(
                update={
                    "detections": (
                        context.incident.detections[0].model_copy(update={"end": START + 2}),
                    )
                }
            )
        }
    )

    result = _diagnose(short)

    assert result.primary_hypothesis == "no_fault"
    assert result.abstained
    assert "Cell congestion" in result.abstain_reason


def test_confidence_formula() -> None:
    # 3 of 4 checks met, and half of one evidence series missing.
    changes = {k: v for k, v in CONGESTION.items() if k != (USERS, "latency_ms")}
    result = _diagnose(_context(changes, gap=(CELL, "traffic_load_mbps")))

    parts = result.confidence_parts
    assert [h.score for h in result.hypotheses][:2] == [0.75, 0.25]
    assert parts.coverage == 0.75
    assert parts.margin == 1
    assert parts.completeness == pytest.approx(1 - 0.5 / 3)
    assert result.confidence == pytest.approx(
        0.6 * 0.75 + 0.3 * 1 + 0.1 * parts.completeness, abs=1e-4
    )
    assert _diagnose(_context(changes), threshold=0.9).abstained


def test_shared_ancestor_when_the_top_component_is_not_affected() -> None:
    changes = {("CELL-01", "sinr_db"): 20, ("CELL-02", "sinr_db"): 20}

    finding = _diagnose(_context(changes)).topology_finding

    assert "share DU-01 upstream" in finding


def test_a_silent_component_is_not_mistaken_for_a_healthy_or_faulty_one() -> None:
    context = _context({(CELL, "traffic_load_mbps"): 80})
    silent = context.model_copy(
        update={
            "series": tuple(
                s.model_copy(update={"values": (None,) * 360}) if s.component_key == USERS else s
                for s in context.series
            )
        }
    )

    summary = summarize(silent)[USERS, "latency_ms"]
    assert (summary.change, summary.typical, summary.missing_ratio) == (None, None, 1)
    congestion = next(h for h in _diagnose(silent).hypotheses if h.hypothesis == "cell_congestion")
    assert congestion.checks[-1].detail == "UEG-01 reported no data."


def test_a_component_that_stops_reporting_is_a_symptom_with_evidence() -> None:
    changes = {
        ("CELL-01", "availability"): 1,
        ("CELL-01", "throughput_mbps"): 1,
        (USERS, "throughput_mbps"): 1,
    }
    context = _context(changes)
    dead = context.model_copy(
        update={
            "series": tuple(
                s.model_copy(update={"values": (*s.values[:START], *(None,) * (360 - START))})
                if s.component_key == "RU-01"
                else s
                for s in context.series
            )
        }
    )

    result = _diagnose(dead)

    assert (result.primary_hypothesis, result.root_component) == ("radio_unit_failure", "RU-01")
    assert result.confidence_parts.completeness == 1
    silent = next(e for e in result.evidence if e.component_key == "RU-01")
    assert (silent.observed_value, silent.baseline_value) == (None, 50)
    assert silent.observation.endswith("stopped reporting, usually 50 %")


@pytest.mark.parametrize(
    ("changes", "expected", "root"),
    [
        (
            {
                (CELL, "traffic_load_mbps"): 80,
                (CELL, "prb_utilization_pct"): 90,
                (USERS, "active_ues"): 90,
            },
            "traffic_surge",
            USERS,
        ),
        (
            {
                (CELL, "availability"): 0,
                (CELL, "traffic_load_mbps"): 0,
                (USERS, "active_ues"): 0,
                ("CELL-02", "traffic_load_mbps"): 60,
            },
            "cell_outage",
            CELL,
        ),
        (
            {
                (CELL, "sinr_db"): 20,
                (CELL, "throughput_mbps"): 30,
                (USERS, "throughput_mbps"): 30,
            },
            "radio_interference",
            CELL,
        ),
        (
            {(CELL, "handover_failure_rate_pct"): 80, (USERS, "packet_loss_pct"): 60},
            "handover_failure",
            CELL,
        ),
        (
            {
                ("DU-01", "cpu_utilization"): 95,
                ("DU-01", "processing_delay_ms"): 90,
                ("UEG-01", "latency_ms"): 70,
                ("UEG-02", "latency_ms"): 70,
            },
            "du_saturation",
            "DU-01",
        ),
    ],
)
def test_similar_faults_are_told_apart(changes: Changes, expected: str, root: str) -> None:
    result = _diagnose(_context(changes))

    assert (result.primary_hypothesis, result.root_component) == (expected, root)
    assert not result.abstained
    assert {(e.component_key, e.metric) for e in result.evidence} == set(changes)


def test_a_drift_is_one_metric_that_changes_slowly() -> None:
    key = ("RU-01", "temperature_c")
    context = _context({key: 50}, [key])
    slow = np.linspace(0, 30, END + 1 - START)

    def with_change(change: np.ndarray) -> InvestigationContext:
        series = []
        for s in context.series:
            if (s.component_key, s.metric) == key:
                values = np.array(s.values, dtype=float)
                values[START : END + 1] += change
                s = s.model_copy(update={"values": tuple(values.tolist())})
            series.append(s)
        return context.model_copy(update={"series": tuple(series)})

    drifting = _diagnose(with_change(slow))
    assert (drifting.primary_hypothesis, drifting.root_component) == ("kpi_drift", "RU-01")
    assert not drifting.abstained
    sudden = _diagnose(with_change(np.full(len(slow), 30.0)))
    assert next(h for h in sudden.hypotheses if h.hypothesis == "kpi_drift").score == 0.5


def test_an_inconsistent_diagnosis_is_rejected() -> None:
    good = _diagnose(_context(LINK_FAULT)).model_dump()

    for change in (
        {"primary_hypothesis": "cell_congestion"},
        {"alternative_hypotheses": ["transport_link_degradation"]},
        {"abstained": True},
        {"confidence": 1.2},
        {"root_cause": "transport_link_degradation"},
    ):
        with pytest.raises(ValidationError):
            Diagnosis(**{**good, **change})


def test_the_backend_starts_without_langgraph() -> None:
    code = "import sys, app.main; assert not {'langgraph', 'sklearn'} & set(sys.modules)"

    subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, check=True, timeout=60)
