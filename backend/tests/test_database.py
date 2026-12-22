"""Schema and seed tests against a real PostgreSQL (skipped when DATABASE_URL is not set)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.evaluation import RunFaultConfig, ScenarioGroundTruth
from app.models.public import (
    NetworkComponent,
    ScenarioDefinition,
    SimulationRun,
    TelemetrySeries,
    Topology,
    TopologyEdge,
)
from scripts.seed import seed_all
from tests.conftest import run_alembic

HIDDEN_TABLES = {"run_fault_configs", "scenario_ground_truth", "scenario_hidden"}


def _snapshot(session: Session) -> dict[str, list]:
    return {
        "topologies": list(session.execute(select(Topology.id, Topology.key).order_by("key"))),
        "components": list(
            session.execute(
                select(NetworkComponent.id, NetworkComponent.component_key).order_by("id")
            )
        ),
        "edges": sorted(session.scalars(select(TopologyEdge.id))),
        "scenarios": sorted(session.scalars(select(ScenarioDefinition.id))),
    }


def _add_run(session: Session) -> SimulationRun:
    run = SimulationRun(
        topology_id=session.scalar(select(Topology.id).where(Topology.key == "demo-small")),
        label="Test run",
        random_seed=1,
        simulator_version="test",
    )
    session.add(run)
    session.flush()
    return run


def test_models_match_migrations(migrated_engine: Engine) -> None:
    result = run_alembic("check")

    assert result.returncode == 0, result.stdout + result.stderr


def test_hidden_tables_live_only_in_the_evaluation_schema(migrated_engine: Engine) -> None:
    inspector = inspect(migrated_engine)

    assert set(inspector.get_table_names(schema="evaluation")) == HIDDEN_TABLES
    assert not HIDDEN_TABLES & set(inspector.get_table_names(schema="public"))


def test_run_table_has_no_column_that_reveals_the_fault(migrated_engine: Engine) -> None:
    columns = {c["name"] for c in inspect(migrated_engine).get_columns("simulation_runs")}

    assert not {c for c in columns if any(w in c for w in ("scenario", "target", "fault"))}


def test_seed_creates_both_topologies_and_is_idempotent(db: Session) -> None:
    first = _snapshot(db)
    seed_all(db)

    assert _snapshot(db) == first
    assert [len(first[k]) for k in ("topologies", "components", "edges", "scenarios")] == [
        2,
        13 + 23,
        12 + 22,
        10,
    ]


def test_seed_restores_changed_rows_and_removes_leftovers(db: Session) -> None:
    before = _snapshot(db)
    topology = db.scalars(select(Topology).where(Topology.key == "demo-small")).one()
    topology.name = "Tampered"
    db.add(
        NetworkComponent(
            topology_id=topology.id, component_key="CELL-99", name="Old", component_type="cell"
        )
    )
    db.flush()

    seed_all(db)
    db.expire_all()

    assert _snapshot(db) == before
    assert topology.name == "Demo small"


def test_transport_links_must_have_a_link_type(db: Session) -> None:
    topology_id = db.scalar(select(Topology.id).limit(1))
    db.add(
        NetworkComponent(
            topology_id=topology_id,
            component_key="LINK-XX-01",
            name="Untyped link",
            component_type="transport_link",
        )
    )

    with pytest.raises(IntegrityError, match="link_type_only_on_links"):
        db.flush()


def test_deleting_a_run_removes_its_telemetry_and_hidden_data(db: Session) -> None:
    run = _add_run(db)
    db.add_all(
        [
            TelemetrySeries(
                run_id=run.id,
                component_id=db.scalar(select(NetworkComponent.id).limit(1)),
                metric_name="latency_ms",
                start_at=datetime(2026, 1, 1, tzinfo=UTC),
                interval_seconds=60,
                values=[1.5, None, 2.5],
            ),
            RunFaultConfig(
                run_id=run.id,
                scenario_id="cell_congestion",
                target_component_key="CELL-01",
                severity="low",
                fault_start=180,
                fault_end=240,
                injection_parameters={},
            ),
            ScenarioGroundTruth(
                run_id=run.id,
                scenario_id="cell_congestion",
                root_cause="cell_congestion",
                affected_component_keys=["CELL-01"],
                expected_symptoms=[],
                expected_checks=[],
            ),
        ]
    )
    db.flush()
    db.expire_all()
    assert db.scalars(select(TelemetrySeries.values)).one() == [1.5, None, 2.5]

    db.execute(delete(SimulationRun).where(SimulationRun.id == run.id))

    for model in (TelemetrySeries, RunFaultConfig, ScenarioGroundTruth):
        assert db.scalar(select(func.count()).select_from(model)) == 0
