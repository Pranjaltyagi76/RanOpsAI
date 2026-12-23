"""Groups related detections, one group per future incident (context/system_design.md §5.4)."""

from collections.abc import Sequence
from functools import cache

from app.services.detection.types import Detection
from app.services.topology.graph import TopologyGraph

MAX_GAP_POINTS = 5
MAX_HOPS = 2


def group_detections(
    detections: Sequence[Detection], graph: TopologyGraph[str]
) -> list[list[Detection]]:
    """Connected components of the "related" relation, ordered by first detection.

    Two detections are related when they are close in time and their components are close to each
    other or depend on each other: a slow backhaul link is many hops away from the users it hurts.
    """

    @cache
    def connected(a: str, b: str) -> bool:
        hops = graph.hop_distance(a, b)
        return hops is not None and (hops <= MAX_HOPS or graph.on_one_path(a, b))

    def related(earlier: Detection, later: Detection) -> bool:
        return later.start - earlier.end <= MAX_GAP_POINTS and connected(
            earlier.component_key, later.component_key
        )

    ordered = sorted(detections, key=lambda d: (d.start, d.end, d.component_key, d.metric))
    parent = list(range(len(ordered)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for later in range(len(ordered)):
        for earlier in range(later):
            if related(ordered[earlier], ordered[later]):
                a, b = sorted((root(earlier), root(later)))
                parent[b] = a

    groups: dict[int, list[Detection]] = {}
    for index, detection in enumerate(ordered):
        groups.setdefault(root(index), []).append(detection)
    return list(groups.values())
