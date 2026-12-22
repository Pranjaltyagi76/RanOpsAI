import json

from app.services.faults.scenarios import SCENARIOS
from app.services.topology.blueprints import BLUEPRINTS


def test_all_ten_scenarios_are_defined_once() -> None:
    ids = [scenario.id for scenario in SCENARIOS]

    assert len(ids) == len(set(ids)) == 10
    assert "normal_variation" in ids


def test_every_scenario_has_an_eligible_target_in_every_topology() -> None:
    for scenario in SCENARIOS:
        for blueprint in BLUEPRINTS:
            assert any(
                c.component_type in scenario.target_types
                and (not scenario.target_link_types or c.link_type in scenario.target_link_types)
                for c in blueprint.components
            ), f"{scenario.id} has no target in {blueprint.key}"


def test_target_requirements_are_json_serializable() -> None:
    backhaul = next(s for s in SCENARIOS if s.id == "backhaul_degradation")

    assert json.loads(json.dumps(backhaul.target_requirements)) == {
        "component_types": ["transport_link"],
        "link_types": ["backhaul", "midhaul"],
    }
