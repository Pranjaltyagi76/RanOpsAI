"""Title and summary of an incident, worded only from its detections (FR-INC-02)."""

from collections.abc import Sequence

from app.core.enums import IncidentSeverity
from app.core.metrics import METRICS
from app.services.detection import stat
from app.services.detection.types import MULTIVARIATE, Detection
from app.services.topology.graph import TopologyGraph

_RANK = {severity: rank for rank, severity in enumerate(IncidentSeverity)}


def worst(detections: Sequence[Detection]) -> IncidentSeverity:
    return max((d.severity for d in detections), key=_RANK.__getitem__)


def upstream_first(detections: Sequence[Detection], graph: TopologyGraph[str]) -> list[str]:
    """Keys of the affected components, nearest to the core first, then by first detection."""
    first_seen: dict[str, int] = {}
    for detection in detections:
        key = detection.component_key
        first_seen[key] = min(detection.start, first_seen.get(key, detection.start))
    return sorted(first_seen, key=lambda key: (len(graph.upstream(key)), first_seen[key], key))


def dominant(detections: Sequence[Detection], component_key: str) -> Detection:
    """The clearest detection of one component.

    Single metrics come before multivariate detections, which name no metric. Scores are only
    compared within the statistical detector: each detector has its own scale.
    """
    return max(
        (d for d in detections if d.component_key == component_key),
        key=lambda d: (
            d.metric != MULTIVARIATE,
            _RANK[d.severity],
            d.detector == stat.NAME,
            d.score,
            -d.start,
            d.metric,
        ),
    )


def title(detections: Sequence[Detection], graph: TopologyGraph[str]) -> str:
    components = upstream_first(detections, graph)
    lead = dominant(detections, components[0])
    metric = lead.features[0].metric if lead.metric == MULTIVARIATE else lead.metric
    text = f"{METRICS[metric].label} anomaly on {components[0]}"
    related = len(components) - 1
    if related:
        text += f" + {related} related component{'s' if related > 1 else ''}"
    return text


def summary(detections: Sequence[Detection], graph: TopologyGraph[str]) -> str:
    components = upstream_first(detections, graph)
    return (
        f"{_count(len(detections), 'detection')} on {_count(len(components), 'component')}. "
        f"Clearest sign on {components[0]}, the affected component nearest to the core: "
        f"{dominant(detections, components[0]).explanation}"
    )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"
