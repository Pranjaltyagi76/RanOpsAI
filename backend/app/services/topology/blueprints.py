"""Definitions of the two seeded topologies (context/system_design.md §1.3).

Both are the same tree with a different fan-out:
CORE → backhaul → CU → midhaul → DU → fronthaul → RU → CELL → UE group.
Bump `version` whenever a blueprint changes.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from app.core.enums import ComponentType, LinkType


@dataclass(frozen=True)
class ComponentBlueprint:
    key: str
    name: str
    component_type: ComponentType
    link_type: LinkType | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TopologyBlueprint:
    key: str
    name: str
    description: str
    version: int
    components: tuple[ComponentBlueprint, ...]
    edges: tuple[tuple[str, str], ...]  # (upstream key, downstream key)


_LINKS: dict[LinkType, tuple[str, str, dict[str, Any]]] = {
    LinkType.BACKHAUL: ("BH", "Backhaul", {"interface": "NG", "capacity_gbps": 10}),
    LinkType.MIDHAUL: ("MH", "Midhaul", {"interface": "F1", "capacity_gbps": 10}),
    LinkType.FRONTHAUL: (
        "FH",
        "Fronthaul",
        {"interface": "O-RAN 7.2x (eCPRI)", "capacity_gbps": 25},
    ),
}


def _link(link_type: LinkType, number: int) -> ComponentBlueprint:
    code, label, metadata = _LINKS[link_type]
    return ComponentBlueprint(
        key=f"LINK-{code}-{number:02d}",
        name=f"{label} link {number}",
        component_type=ComponentType.TRANSPORT_LINK,
        link_type=link_type,
        metadata=dict(metadata),
    )


def _radio_branch(number: int) -> Iterator[ComponentBlueprint]:
    """The chain hanging off a DU: fronthaul → RU → cell → UE group."""
    yield _link(LinkType.FRONTHAUL, number)
    yield ComponentBlueprint(
        f"RU-{number:02d}",
        f"Radio Unit {number}",
        ComponentType.RU,
        metadata={"band": "n78", "antenna_config": "4T4R"},
    )
    yield ComponentBlueprint(
        f"CELL-{number:02d}",
        f"Cell {number}",
        ComponentType.CELL,
        metadata={"band": "n78", "bandwidth_mhz": 100, "pci": 100 + number},
    )
    yield ComponentBlueprint(
        f"UEG-{number:02d}",
        f"UE group {number}",
        ComponentType.UE_GROUP,
        metadata={"service_profile": "eMBB"},
    )


def _build(
    *, key: str, name: str, description: str, version: int, dus: int, rus_per_du: int
) -> TopologyBlueprint:
    components: list[ComponentBlueprint] = []
    edges: list[tuple[str, str]] = []

    def add(component: ComponentBlueprint, parent: str | None) -> str:
        components.append(component)
        if parent is not None:
            edges.append((parent, component.key))
        return component.key

    core = add(
        ComponentBlueprint(
            "CORE-01", "Core endpoint 1", ComponentType.CORE, metadata={"network": "5G SA"}
        ),
        None,
    )
    backhaul = add(_link(LinkType.BACKHAUL, 1), core)
    cu = add(ComponentBlueprint("CU-01", "Central Unit 1", ComponentType.CU), backhaul)

    for du_number in range(1, dus + 1):
        midhaul = add(_link(LinkType.MIDHAUL, du_number), cu)
        du = add(
            ComponentBlueprint(
                f"DU-{du_number:02d}", f"Distributed Unit {du_number}", ComponentType.DU
            ),
            midhaul,
        )
        first_ru = (du_number - 1) * rus_per_du + 1
        for ru_number in range(first_ru, first_ru + rus_per_du):
            parent = du
            for component in _radio_branch(ru_number):
                parent = add(component, parent)

    return TopologyBlueprint(key, name, description, version, tuple(components), tuple(edges))


DEMO_SMALL = _build(
    key="demo-small",
    name="Demo small",
    description="One DU serving two cells. The simplest network that still has a shared path.",
    version=1,
    dus=1,
    rus_per_du=2,
)

DEMO_MEDIUM = _build(
    key="demo-medium",
    name="Demo medium",
    description=(
        "Two DUs under one CU, serving four cells. A DU fault affects only its own cells, "
        "while a CU or backhaul fault affects all of them."
    ),
    version=1,
    dus=2,
    rus_per_du=2,
)

BLUEPRINTS: tuple[TopologyBlueprint, ...] = (DEMO_SMALL, DEMO_MEDIUM)
