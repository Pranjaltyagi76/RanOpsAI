"""Runs all detectors over one run's telemetry, in memory."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any

from app.core.enums import ComponentType
from app.core.versions import DRIFT_VERSION, GAP_VERSION, IFOREST_VERSION, STAT_VERSION
from app.services.detection import drift, gap, iforest, stat
from app.services.detection.drift import DriftConfig
from app.services.detection.gap import GapConfig
from app.services.detection.iforest import IForestConfig
from app.services.detection.stat import StatConfig
from app.services.detection.types import Detection
from app.services.simulation.generator import Telemetry


@dataclass(frozen=True)
class DetectorConfig:
    stat: StatConfig = field(default_factory=StatConfig)
    iforest: IForestConfig = field(default_factory=IForestConfig)
    gap: GapConfig = field(default_factory=GapConfig)
    drift: DriftConfig = field(default_factory=DriftConfig)

    def describe(self) -> dict[str, dict[str, Any]]:
        """Version and settings per detector: enough to reproduce a result."""
        return {
            stat.NAME: {"version": STAT_VERSION, **asdict(self.stat)},
            iforest.NAME: {
                "version": IFOREST_VERSION,
                "model_id": self.iforest.model_id,
                **asdict(self.iforest),
            },
            gap.NAME: {"version": GAP_VERSION, **asdict(self.gap)},
            drift.NAME: {"version": DRIFT_VERSION, **asdict(self.drift)},
        }


DEFAULT_CONFIG = DetectorConfig()


def detect(
    telemetry: Telemetry,
    components: Mapping[str, ComponentType],
    config: DetectorConfig = DEFAULT_CONFIG,
) -> list[Detection]:
    """All detections, ordered by start time."""
    detections = iforest.detect(telemetry, components, config.iforest)
    for (component_key, metric), values in telemetry.items():
        jumps = stat.detect(component_key, metric, values, config.stat)
        detections += jumps
        detections += drift.detect(component_key, metric, values, config.drift, jumps)
        detections += gap.detect(component_key, metric, values, config.gap)
    return sorted(detections, key=lambda d: (d.start, d.component_key, d.metric, d.detector))
