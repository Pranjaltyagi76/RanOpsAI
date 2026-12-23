"""Public description of the detectors."""

from dataclasses import dataclass
from typing import Any

from app.services.detection import drift, gap, iforest, stat
from app.services.detection.engine import DEFAULT_CONFIG


@dataclass(frozen=True)
class DetectorInfo:
    name: str
    label: str
    description: str
    version: str
    parameters: dict[str, Any]


_TEXT = {
    stat.NAME: (
        "Statistical",
        "Compares each point with the median of the hour before it and alerts when a metric "
        "moves too far in its bad direction for several points in a row.",
    ),
    iforest.NAME: (
        "Isolation Forest",
        "Learns from fault-free runs which combinations of a component's metrics are common, "
        "and alerts on combinations that are not.",
    ),
    gap.NAME: ("Data gap", "Alerts when a metric stops reporting for several points in a row."),
    drift.NAME: (
        "Slow drift",
        "Compares the last minutes with an hour that ended an hour ago, and alerts on changes "
        "too slow for the statistical detector.",
    ),
}


def list_detectors() -> list[DetectorInfo]:
    detectors = []
    for name, settings in DEFAULT_CONFIG.describe().items():
        label, description = _TEXT[name]
        parameters = {key: value for key, value in settings.items() if key != "version"}
        detectors.append(DetectorInfo(name, label, description, settings["version"], parameters))
    return detectors
