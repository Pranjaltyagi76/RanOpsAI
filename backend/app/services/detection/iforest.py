"""Isolation Forest detector (context/system_design.md §5.2).

One model per component type judges all metrics of a component together. Models are trained on
fault-free runs from the training seeds on first use and kept in memory, never on disk (ADR-09).
scikit-learn is imported only when a model is needed, to keep the idle process small.
"""

import hashlib
import json
import logging
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

from app.core.enums import ComponentType
from app.core.metrics import METRICS, METRICS_BY_COMPONENT_TYPE
from app.core.seeds import TRAINING_SEEDS
from app.core.versions import IFOREST_VERSION, SIM_VERSION
from app.services.detection.types import (
    MULTIVARIATE,
    Detection,
    Feature,
    format_value,
    persistent_runs,
    severity_of,
)
from app.services.simulation.generator import SimTopology, Telemetry, generate_normal
from app.services.topology.blueprints import BLUEPRINTS

if TYPE_CHECKING:
    from sklearn.ensemble import IsolationForest

logger = logging.getLogger(__name__)

NAME = "iforest"
TOP_FEATURES = 3


@dataclass(frozen=True)
class IForestConfig:
    trees: int = 100
    max_samples: int = 256
    random_state: int = 42
    # Share of the training points that score below the alert threshold.
    quantile: float = 0.995
    persistence: int = 3
    training_seeds: tuple[int, int] = (TRAINING_SEEDS.start, TRAINING_SEEDS.start + 19)
    training_points: int = 360
    training_warmup: int = 180

    @property
    def model_id(self) -> str:
        """Identifies the model: the same id always means the same training inputs."""
        identity = [IFOREST_VERSION, SIM_VERSION, [b.key for b in BLUEPRINTS], asdict(self)]
        return hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class TypeModel:
    forest: "IsolationForest"
    mean: NDArray[np.float64]
    std: NDArray[np.float64]
    threshold: float

    def standardize(self, rows: NDArray[np.float64]) -> NDArray[np.float64]:
        return (rows - self.mean) / self.std

    def score(self, rows: NDArray[np.float64]) -> NDArray[np.float64]:
        """Higher means more unusual. Not a probability."""
        return -self.forest.score_samples(self.standardize(rows))


@dataclass(frozen=True)
class TrainedModels:
    by_type: dict[ComponentType, TypeModel]
    training_data_hash: str


@lru_cache(maxsize=1)
def trained_models(config: IForestConfig) -> TrainedModels:
    from sklearn.ensemble import IsolationForest

    started = time.perf_counter()
    rows: dict[ComponentType, list[NDArray[np.float64]]] = {}
    first, last = config.training_seeds
    for blueprint in BLUEPRINTS:
        topology = SimTopology.from_blueprint(blueprint)
        for seed in range(first, last + 1):
            telemetry = generate_normal(topology, seed, config.training_points)
            for component in topology.components:
                features = _features(telemetry, component.key, component.component_type)
                rows.setdefault(component.component_type, []).append(
                    features[config.training_warmup :]
                )

    digest = hashlib.sha256()
    models = {}
    for component_type, parts in rows.items():
        data = np.concatenate(parts)
        digest.update(data.astype(np.float32).tobytes())
        mean, std = data.mean(axis=0), data.std(axis=0)
        forest = IsolationForest(
            n_estimators=config.trees,
            max_samples=config.max_samples,
            contamination="auto",
            random_state=config.random_state,
        ).fit((data - mean) / std)
        scores = -forest.score_samples((data - mean) / std)
        threshold = float(np.quantile(scores, config.quantile))
        models[component_type] = TypeModel(forest, mean, std, threshold)

    logger.info(
        "isolation forest trained",
        extra={
            "model_id": config.model_id,
            "rows": sum(len(part) for parts in rows.values() for part in parts),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        },
    )
    return TrainedModels(models, digest.hexdigest()[:16])


def _features(
    telemetry: Telemetry, component_key: str, component_type: ComponentType
) -> NDArray[np.float64]:
    """One row per point, one column per metric."""
    columns = [telemetry[component_key, m] for m in METRICS_BY_COMPONENT_TYPE[component_type]]
    return np.column_stack(columns).astype(np.float64)


def detect(
    telemetry: Telemetry, components: Mapping[str, ComponentType], config: IForestConfig
) -> list[Detection]:
    models = trained_models(config).by_type
    detections = []
    for component_type in dict.fromkeys(components.values()):
        keys = [key for key, kind in components.items() if kind == component_type]
        features = {key: _features(telemetry, key, component_type) for key in keys}
        # Points with a missing metric cannot be judged and are skipped.
        observed = {
            key: np.flatnonzero(~np.isnan(rows).any(axis=1)) for key, rows in features.items()
        }
        complete = [features[key][observed[key]] for key in keys]
        if not sum(map(len, complete)):
            continue
        # One call for all components of a type: each call has a fixed cost per tree.
        model = models[component_type]
        scores = np.split(
            model.score(np.concatenate(complete)), np.cumsum([len(rows) for rows in complete])[:-1]
        )
        for key, rows, score in zip(keys, complete, scores, strict=True):
            for first, stop in persistent_runs(score > model.threshold, config.persistence):
                peak = first + int(np.argmax(score[first:stop]))
                detections.append(
                    _detection(
                        key,
                        component_type,
                        model,
                        start=int(observed[key][first]),
                        end=int(observed[key][stop - 1]),
                        score=float(score[peak]),
                        row=rows[peak],
                    )
                )
    return detections


def _detection(
    component_key: str,
    component_type: ComponentType,
    model: TypeModel,
    *,
    start: int,
    end: int,
    score: float,
    row: NDArray[np.float64],
) -> Detection:
    metrics = METRICS_BY_COMPONENT_TYPE[component_type]
    deviations = model.standardize(row)
    top = np.argsort(-np.abs(deviations), kind="stable")[:TOP_FEATURES]
    features = tuple(
        Feature(metrics[i], float(row[i]), float(model.mean[i]), float(deviations[i])) for i in top
    )
    listed = ", ".join(
        f"{METRICS[f.metric].label} {format_value(f.observed, METRICS[f.metric].unit)}"
        for f in features
    )
    return Detection(
        component_key=component_key,
        metric=MULTIVARIATE,
        detector=NAME,
        detector_version=IFOREST_VERSION,
        start=start,
        end=end,
        score=score,
        threshold=model.threshold,
        severity=severity_of(features[0].deviation),
        explanation=(
            f"Unusual combination of values, led by {listed} "
            f"(score {score:.3f}, alert at {model.threshold:.3f})."
        ),
        features=features,
    )
