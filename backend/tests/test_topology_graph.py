import pytest

from app.services.topology.blueprints import BLUEPRINTS, DEMO_MEDIUM, DEMO_SMALL, TopologyBlueprint
from app.services.topology.graph import TopologyGraph


def graph_of(blueprint: TopologyBlueprint) -> TopologyGraph[str]:
    return TopologyGraph((c.key for c in blueprint.components), blueprint.edges)


@pytest.mark.parametrize(("blueprint", "size"), [(DEMO_SMALL, 13), (DEMO_MEDIUM, 23)])
def test_blueprint_is_a_single_tree(blueprint: TopologyBlueprint, size: int) -> None:
    keys = [c.key for c in blueprint.components]

    assert len(keys) == len(set(keys)) == size
    assert len(blueprint.edges) == size - 1
    assert graph_of(blueprint).impact_set("CORE-01") == set(keys)


@pytest.mark.parametrize("blueprint", BLUEPRINTS, ids=lambda b: b.key)
def test_every_ue_group_reaches_the_core_through_the_full_chain(
    blueprint: TopologyBlueprint,
) -> None:
    graph = graph_of(blueprint)
    kinds = {c.key: c.link_type or c.component_type for c in blueprint.components}

    for key in (k for k in kinds if k.startswith("UEG-")):
        path = [kinds[ancestor].value for ancestor in graph.upstream(key)]
        assert path == ["cell", "ru", "fronthaul", "du", "midhaul", "cu", "backhaul", "core"]


def test_du_fault_affects_only_its_own_cells_in_demo_medium() -> None:
    assert graph_of(DEMO_MEDIUM).impact_set("DU-02") == {
        "DU-02",
        *(f"{prefix}-{n}" for prefix in ("LINK-FH", "RU", "CELL", "UEG") for n in ("03", "04")),
    }


def test_backhaul_fault_affects_every_cell_in_demo_medium() -> None:
    impact = graph_of(DEMO_MEDIUM).impact_set("LINK-BH-01")

    assert {"CELL-01", "CELL-02", "CELL-03", "CELL-04"} <= impact
    assert "CORE-01" not in impact


def test_downstream_reports_hops_nearest_first() -> None:
    assert graph_of(DEMO_SMALL).downstream("RU-01") == {"CELL-01": 1, "UEG-01": 2}


@pytest.mark.parametrize(
    ("a", "b", "hops"),
    [("DU-01", "DU-01", 0), ("CELL-01", "RU-01", 1), ("RU-01", "RU-02", 4), ("DU-01", "DU-02", 4)],
)
def test_hop_distance_ignores_direction(a: str, b: str, hops: int) -> None:
    graph = graph_of(DEMO_MEDIUM)

    assert graph.hop_distance(a, b) == graph.hop_distance(b, a) == hops


def test_hop_distance_is_none_when_disconnected() -> None:
    assert TopologyGraph(["a", "b"], []).hop_distance("a", "b") is None


def test_cycles_are_rejected() -> None:
    with pytest.raises(ValueError, match="cycle"):
        TopologyGraph(["a", "b"], [("a", "b"), ("b", "a")])
