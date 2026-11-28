"""Model artifact loader and cache."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib

from app.core.config import settings


class ModelRegistry:
    """Holds loaded baseline and graph-enhanced model bundles."""

    def __init__(self) -> None:
        self.graph_bundle: dict[str, Any] | None = None
        self.baseline_bundle: dict[str, Any] | None = None
        self.experiment_results: dict[str, Any] | None = None
        self.artifact_dir: Path | None = None

    def load(self, artifact_dir: str | Path | None = None) -> None:
        target = Path(artifact_dir) if artifact_dir else settings.resolved_artifact_dir
        self.artifact_dir = target

        graph_path = target / "graph_enhanced_model.joblib"
        baseline_path = target / "baseline_if.joblib"
        results_path = target / "experiment_results.json"

        self.graph_bundle = joblib.load(graph_path) if graph_path.exists() else None
        self.baseline_bundle = joblib.load(baseline_path) if baseline_path.exists() else None
        if results_path.exists():
            with open(results_path, "r", encoding="utf-8") as f:
                self.experiment_results = json.load(f)
        else:
            self.experiment_results = None

    @property
    def is_ready(self) -> bool:
        return self.graph_bundle is not None


registry = ModelRegistry()
