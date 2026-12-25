"""Seed reference data: topologies, scenario definitions (public and hidden part), and runbooks.

Run from a developer machine, never on server start-up (ADR-12):

    python -m scripts.seed
    python -m scripts.seed --showcase   # also the showcase run and benchmark (scripts/showcase.py)

Uses DIRECT_DATABASE_URL (falling back to DATABASE_URL). Idempotent: rows are upserted by their
natural key, so ids stay stable across runs and existing simulation runs keep working.
"""

import argparse
import sys
import uuid
from typing import Any

from sqlalchemy import create_engine, delete, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.public import NetworkComponent, ScenarioDefinition, Topology, TopologyEdge
from app.services.evaluation import writer
from app.services.faults.scenarios import SCENARIOS
from app.services.faults.templates import TEMPLATES
from app.services.runbooks import catalogue
from app.services.runbooks import service as runbooks
from app.services.topology.blueprints import BLUEPRINTS, TopologyBlueprint


def seed_topology(session: Session, blueprint: TopologyBlueprint) -> uuid.UUID:
    values = {
        "name": blueprint.name,
        "description": blueprint.description,
        "version": blueprint.version,
    }
    topology_id = session.execute(
        insert(Topology)
        .values(key=blueprint.key, **values)
        .on_conflict_do_update(index_elements=["key"], set_=values)
        .returning(Topology.id)
    ).scalar_one()

    ids: dict[str, uuid.UUID] = {}
    for component in blueprint.components:
        fields: dict[Any, Any] = {
            NetworkComponent.name: component.name,
            NetworkComponent.component_type: component.component_type.value,
            NetworkComponent.link_type: component.link_type.value if component.link_type else None,
            NetworkComponent.attributes: component.metadata,
        }
        ids[component.key] = session.execute(
            insert(NetworkComponent)
            .values(
                {
                    NetworkComponent.topology_id: topology_id,
                    NetworkComponent.component_key: component.key,
                    **fields,
                }
            )
            .on_conflict_do_update(index_elements=["topology_id", "component_key"], set_=fields)
            .returning(NetworkComponent.id)
        ).scalar_one()

    # Drop leftovers from an older blueprint. Components still used by runs make this fail
    # (foreign key), which is intended: publish such a change under a new topology key.
    edges = [(ids[source], ids[target]) for source, target in blueprint.edges]
    session.execute(
        delete(TopologyEdge).where(
            TopologyEdge.topology_id == topology_id,
            tuple_(TopologyEdge.source_component_id, TopologyEdge.target_component_id).not_in(
                edges
            ),
        )
    )
    session.execute(
        delete(NetworkComponent).where(
            NetworkComponent.topology_id == topology_id,
            NetworkComponent.component_key.not_in(ids),
        )
    )
    session.execute(
        insert(TopologyEdge)
        .values(
            [
                {
                    TopologyEdge.topology_id: topology_id,
                    TopologyEdge.source_component_id: source,
                    TopologyEdge.target_component_id: target,
                }
                for source, target in edges
            ]
        )
        .on_conflict_do_nothing()
    )
    return topology_id


def seed_scenarios(session: Session) -> None:
    for scenario in SCENARIOS:
        values = {
            "name": scenario.name,
            "fault_type": scenario.fault_type,
            "description": scenario.description,
            "severity_options": [option.value for option in scenario.severity_options],
            "target_requirements": scenario.target_requirements,
            "scenario_version": scenario.version,
        }
        session.execute(
            insert(ScenarioDefinition)
            .values(id=scenario.id, **values)
            .on_conflict_do_update(index_elements=["id"], set_=values)
        )
    for scenario_id, template in TEMPLATES.items():
        writer.record_scenario(session, scenario_id, template)


def seed_all(session: Session) -> None:
    for blueprint in BLUEPRINTS:
        seed_topology(session, blueprint)
    seed_scenarios(session)
    runbooks.seed(session)


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed reference data.")
    parser.add_argument(
        "--showcase", action="store_true", help="also compute the showcase run and benchmark"
    )
    args = parser.parse_args()
    url = get_settings().migration_database_url
    if not url:
        print("Set DIRECT_DATABASE_URL (or DATABASE_URL) before seeding.", file=sys.stderr)
        return 1

    engine = create_engine(url)
    with Session(engine) as session, session.begin():
        seed_all(session)
    engine.dispose()

    for blueprint in BLUEPRINTS:
        print(f"{blueprint.key}: {len(blueprint.components)} components")
    print(f"scenarios: {len(SCENARIOS)}")
    print(f"runbooks: {len(catalogue.runbooks())}")

    if args.showcase:
        # Here, not at the top: it loads the detectors and the investigation workflow.
        from scripts.benchmark import current_commit
        from scripts.showcase import seed_showcase

        with Session(engine, expire_on_commit=False) as session:
            showcase = seed_showcase(session, get_settings(), current_commit())
        engine.dispose()
        state = "created" if showcase.created else "already there, kept"
        print(f"showcase ({state}): run {showcase.run_id}, benchmark {showcase.benchmark_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
