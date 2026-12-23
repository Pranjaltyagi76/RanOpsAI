"""Geometry of the small line charts in reports; the template draws them as SVG."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.services.simulation.telemetry import SeriesSlice

WIDTH, HEIGHT = 640, 110


@dataclass(frozen=True)
class Chart:
    title: str
    unit: str
    lines: list[str]  # points of one polyline each: a gap in the data starts a new one
    baseline: float
    window: tuple[float, float]  # left edge and width of the incident
    low: float
    high: float
    start: datetime
    end: datetime
    width: int = WIDTH
    height: int = HEIGHT


def draw(
    title: str, series: SeriesSlice, baseline: float, started_at: datetime, ended_at: datetime
) -> Chart:
    reported = [value for value in series.values if value is not None]
    low, high = min(reported, default=baseline), max(reported, default=baseline)
    low, high = min(low, baseline), max(high, baseline)
    start, end = series.timestamps[0], series.timestamps[-1]
    length = (end - start).total_seconds() or 1

    def x(at: datetime) -> float:
        return round(min(max((at - start).total_seconds() / length, 0), 1) * WIDTH, 1)

    def y(value: float) -> float:
        return round(HEIGHT * (1 - (value - low) / ((high - low) or 1)), 1)

    left = x(started_at)
    return Chart(
        title=title,
        unit=series.metric.unit,
        lines=[
            " ".join(f"{x(at)},{y(value)}" for at, value in part)
            for part in _without_gaps(series.timestamps, series.values)
        ],
        baseline=y(baseline),
        window=(left, max(2, round(x(ended_at) - left, 1))),
        low=low,
        high=high,
        start=start,
        end=end,
    )


def _without_gaps(
    timestamps: Sequence[datetime], values: Sequence[float | None]
) -> list[list[tuple[datetime, float]]]:
    parts: list[list[tuple[datetime, float]]] = [[]]
    for at, value in zip(timestamps, values, strict=True):
        if value is not None:
            parts[-1].append((at, value))
        elif parts[-1]:
            parts.append([])
    return [part for part in parts if part]
