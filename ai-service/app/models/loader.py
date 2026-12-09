"""Model artifact loader with startup lifecycle caching."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
import joblib

from app.core.logging import logger


@dataclass
class LoadedModelBundle:
    """In-memory trained model bundle and metadata loaded from artifacts/."""

    model_name: str
    model_version: str
    approach: str
    score_semantics: str
    scaler: Any
    isolation_forest: Any
    feature_names: list[str]
    score_min: float
    score_max: float
    default_threshold: float
    feature_medians: dict[str, float]
    feature_stds: dict[str, float]
    severity_thresholds: dict[str, list[float]]
    graph_scaler: Any | None = None
    graph_isolation_forest: Any | None = None
    graph_score_min: float = 0.0
    graph_score_max: float = 1.0
    rf_scaler: Any | None = None
    rf_model: Any | None = None
    rf_weight: float = 0.75
    baseline_rf_scaler: Any | None = None
    baseline_rf_model: Any | None = None


class ModelRegistry:
    """Holds the loaded model bundle in memory across FastAPI requests."""

    def __init__(self) -> None:
        self.bundle: LoadedModelBundle | None = None
        self.load_error: str | None = None

    @property
    def is_ready(self) -> bool:
        return self.bundle is not None and self.load_error is None

    def load(self, artifact_dir: Path) -> bool:
        """Load serialized joblib bundle and metadata.json from disk."""
        bundle_path = artifact_dir / "model_bundle.joblib"
        meta_path = artifact_dir / "metadata.json"

        if not bundle_path.exists():
            self.bundle = None
            self.load_error = f"Model artifact file not found at {bundle_path.name}."
            logger.error("Model load failed: missing artifact file.")
            return False

        try:
            raw = joblib.load(bundle_path)
            severity_thresholds = {
                "LOW": [0.0, 0.55],
                "MEDIUM": [0.55, 0.72],
                "HIGH": [0.72, 0.86],
                "CRITICAL": [0.86, 1.0],
            }
            if meta_path.exists():
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                severity_thresholds = meta.get("severity_thresholds", severity_thresholds)

            self.bundle = LoadedModelBundle(
                model_name=str(raw["model_name"]),
                model_version=str(raw["model_version"]),
                approach=str(raw["approach"]),
                score_semantics=str(raw.get("score_semantics", "normalized_anomaly_score_not_probability")),
                scaler=raw["scaler"],
                isolation_forest=raw["isolation_forest"],
                feature_names=list(raw["feature_names"]),
                score_min=float(raw["score_min"]),
                score_max=float(raw["score_max"]),
                default_threshold=float(raw["default_threshold"]),
                feature_medians=dict(raw["feature_medians"]),
                feature_stds=dict(raw["feature_stds"]),
                severity_thresholds=severity_thresholds,
                graph_scaler=raw.get("graph_scaler"),
                graph_isolation_forest=raw.get("graph_isolation_forest"),
                graph_score_min=float(raw.get("graph_score_min", 0.0)),
                graph_score_max=float(raw.get("graph_score_max", 1.0)),
                rf_scaler=raw.get("rf_scaler"),
                rf_model=raw.get("rf_model"),
                rf_weight=float(raw.get("rf_weight", 0.75)),
                baseline_rf_scaler=raw.get("baseline_rf_scaler"),
                baseline_rf_model=raw.get("baseline_rf_model"),
            )
            self.load_error = None
            logger.info(
                "Loaded model %s v%s (%s)",
                self.bundle.model_name,
                self.bundle.model_version,
                self.bundle.approach,
            )
            return True
        except Exception as exc:  # pragma: no cover - defensive runtime guard
            self.bundle = None
            self.load_error = f"Failed to load model artifact: {type(exc).__name__}"
            logger.exception("Model load failed")
            return False


model_registry = ModelRegistry()
