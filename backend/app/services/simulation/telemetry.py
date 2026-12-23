"""Telemetry storage and reads. One database row per series, never per point (ADR-02)."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
from numpy.typing import NDArray
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.core.enums import JobStatus
from app.core.errors import AppError, NotFoundError
from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE, Metric
from app.models.public import NetworkComponent, SimulationRun, TelemetrySeries
from app.services.simulation.generator import Telemetry
from app.services.topology.service import LoadedTopology

# Fixed, so a run's timestamps are as reproducible as its values.
RUN_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)


def time_at(run: SimulationRun, point: int) -> datetime:
    """Simulated time of a point index."""
    return RUN_EPOCH + point * timedelta(seconds=run.run_parameters["interval_seconds"])


_Limit = NDArray[np.float64] | None
Bounds = Callable[[str, NDArray[np.float64]], tuple[_Limit, _Limit]]


@dataclass(frozen=True)
class SeriesSlice:
    metric: Metric
    timestamps: list[datetime]
    values: list[float | None]
    minimums: list[float | None]
    maximums: list[float | None]
    downsampled: bool
    # Lowest and highest normal value per point; None for a side that is not watched.
    lows: list[float | None] | None = None
    highs: list[float | None] | None = None


@dataclass(frozen=True)
class ComponentTelemetry:
    component: NetworkComponent
    interval_seconds: int
    series: list[SeriesSlice]


def store(
    session: Session, run: SimulationRun, topology: LoadedTopology, series: Telemetry
) -> None:
    ids = {c.component_key: c.id for c in topology.components.values()}
    session.execute(
        insert(TelemetrySeries),
        [
            {
                "run_id": run.id,
                "component_id": ids[component_key],
                "metric_name": metric,
                "start_at": RUN_EPOCH,
                "interval_seconds": run.run_parameters["interval_seconds"],
                "values": _nan_to_none(values),
            }
            for (component_key, metric), values in series.items()
        ],
    )


def load(session: Session, run: SimulationRun, topology: LoadedTopology) -> Telemetry:
    """All series of a run at full resolution; missing points are NaN."""
    rows = session.execute(
        select(
            TelemetrySeries.component_id, TelemetrySeries.metric_name, TelemetrySeries.values
        ).where(TelemetrySeries.run_id == run.id)
    )
    return {
        (topology.components[component_id].component_key, metric): np.array(
            values, dtype=np.float32
        )
        for component_id, metric, values in rows
    }


def read(
    session: Session,
    run: SimulationRun,
    *,
    component_id: uuid.UUID,
    metric: str | None,
    start: datetime | None,
    end: datetime | None,
    max_points: int,
    bounds: Bounds | None = None,
) -> ComponentTelemetry:
    """Series of one component, limited to [start, end] and averaged down to `max_points`.

    `bounds` computes the normal range of a whole series; it is then cut and averaged alike.
    """
    if run.status != JobStatus.COMPLETED:
        raise AppError("This run has no telemetry yet.", code="run_not_completed", status_code=409)
    component = session.get(NetworkComponent, component_id)
    if component is None or component.topology_id != run.topology_id:
        raise NotFoundError("Component not found in this run.", code="component_not_found")

    query = select(TelemetrySeries).where(
        TelemetrySeries.run_id == run.id, TelemetrySeries.component_id == component_id
    )
    if metric is not None:
        query = query.where(TelemetrySeries.metric_name == metric)
    rows = list(session.scalars(query))
    if not rows:
        raise NotFoundError("This component has no such metric.", code="metric_not_found")

    order = METRICS_BY_COMPONENT_TYPE[component.component_type]
    rows.sort(key=lambda row: order.index(row.metric_name))
    return ComponentTelemetry(
        component=component,
        interval_seconds=rows[0].interval_seconds,
        series=[_slice(row, start, end, max_points, bounds) for row in rows],
    )


def _slice(
    row: TelemetrySeries,
    start: datetime | None,
    end: datetime | None,
    max_points: int,
    bounds: Bounds | None,
) -> SeriesSlice:
    interval = timedelta(seconds=row.interval_seconds)
    values = np.array(row.values, dtype=np.float64)  # None becomes NaN
    limits = bounds(row.metric_name, values) if bounds else (None, None)
    # First point at or after `start`; last point at or before `end`.
    first = max(0, -((row.start_at - start) // interval)) if start else 0
    stop = max(0, (end - row.start_at) // interval + 1) if end else len(values)
    values = values[first:stop]

    bucket = max(1, -(-len(values) // max_points))
    means, minimums, maximums = downsample(values, bucket)
    lows, highs = (
        None if limit is None else _nan_to_none(downsample(limit[first:stop], bucket)[0])
        for limit in limits
    )
    return SeriesSlice(
        metric=METRICS[row.metric_name],
        timestamps=[
            row.start_at + (first + index * bucket) * interval for index in range(len(means))
        ],
        values=_nan_to_none(means),
        minimums=_nan_to_none(minimums),
        maximums=_nan_to_none(maximums),
        downsampled=bucket > 1,
        lows=lows,
        highs=highs,
    )


def downsample(
    values: NDArray[np.float64], bucket: int
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Mean, min, and max per bucket, ignoring gaps; an all-gap bucket stays a gap."""
    if bucket == 1:
        return values, values, values
    padding = -len(values) % bucket
    rows = np.pad(values, (0, padding), constant_values=np.nan).reshape(-1, bucket)
    counts = np.count_nonzero(~np.isnan(rows), axis=1)
    empty = counts == 0
    means = np.where(empty, np.nan, np.nansum(rows, axis=1) / np.maximum(counts, 1))
    minimums = np.where(empty, np.nan, np.fmin.reduce(rows, axis=1))
    maximums = np.where(empty, np.nan, np.fmax.reduce(rows, axis=1))
    return means, minimums, maximums


def _nan_to_none(values: NDArray[np.floating]) -> list[float | None]:
    return [None if value != value else value for value in values.tolist()]
