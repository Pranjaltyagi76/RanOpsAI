"""What each series did during the incident, compared with before it (§6.2)."""

from dataclasses import dataclass

import numpy as np

from app.core.metrics import METRICS
from app.services.detection.stat import MAD_TO_SIGMA
from app.services.detection.types import format_value
from app.services.investigation.context import InvestigationContext
from app.services.runbooks.catalogue import Change

# Long enough that an earlier part of the same fault does not become the "usual" level.
BASELINE_POINTS = 180
# A shorter incident is judged over this many points, so that a brief spike is no lasting change.
MIN_ASSESSED_POINTS = 15
# In units of the usual spread. Healthy series stay below it even as the daily load moves them.
CHANGED = 2.0

SeriesKey = tuple[str, str]


@dataclass(frozen=True)
class SeriesSummary:
    component_key: str
    metric: str
    baseline: float | None  # median before the incident
    typical: float | None  # median during the incident
    shift: float  # from baseline to typical, in units of the usual spread
    change: Change | None  # a lasting change; None if the typical value stayed normal
    # The stored value furthest from the baseline during the incident.
    peak: float | None
    peak_point: int | None
    missing_ratio: float

    @property
    def observation(self) -> str:
        info = METRICS[self.metric]
        verb = "rose" if self.peak > self.baseline else "fell"
        return (
            f"{info.label} {verb} to {format_value(self.peak, info.unit)}, "
            f"usually {format_value(self.baseline, info.unit)}"
        )


def summarize(context: InvestigationContext) -> dict[SeriesKey, SeriesSummary]:
    start, end = context.incident.start, context.incident.end
    return {
        (series.component_key, series.metric): _summary(
            series.component_key,
            series.metric,
            np.array(series.values, dtype=np.float64),  # None becomes NaN
            start,
            end,
        )
        for series in context.series
    }


def _summary(
    component_key: str, metric: str, values: np.ndarray, start: int, end: int
) -> SeriesSummary:
    before = _present(values[max(0, start - BASELINE_POINTS) : start])
    assessed = values[start : max(end + 1, start + MIN_ASSESSED_POINTS)]
    during = values[start : end + 1]
    missing = float(np.isnan(during).mean())
    if not len(before) or not len(_present(during)):
        return SeriesSummary(component_key, metric, None, None, 0, None, None, None, missing)

    baseline = float(np.median(before))
    spread = max(
        MAD_TO_SIGMA * float(np.median(np.abs(before - baseline))), 0.01 * abs(baseline), 1e-6
    )
    typical = float(np.median(_present(assessed)))
    shift = (typical - baseline) / spread
    change: Change | None = None
    if abs(shift) >= CHANGED:
        change = "up" if shift > 0 else "down"

    # A lasting change is best shown by its own extreme, not by a stray value on the other side.
    deviation = during - baseline
    size = {"up": deviation, "down": -deviation, None: np.abs(deviation)}[change]
    peak = int(np.nanargmax(size))
    return SeriesSummary(
        component_key,
        metric,
        baseline,
        typical,
        shift,
        change,
        float(during[peak]),
        start + peak,
        missing,
    )


def _present(values: np.ndarray) -> np.ndarray:
    return values[~np.isnan(values)]
