"""Unit tests for trained model artifact loading, scoring, and explainability."""

from pathlib import Path
import numpy as np
import pandas as pd

from app.core.config import AI_SERVICE_ROOT
from app.graph.builder import SupplyChainGraphBuilder
from app.graph.features import extract_features_from_graph
from app.models.loader import ModelRegistry
from app.models.predictor import ModelPredictor
from app.schemas.request import AnalyzeRequest, SupplyChainSnapshot


def test_model_loads_and_scores_sample_snapshot():
    registry = ModelRegistry()
    assert registry.load(AI_SERVICE_ROOT / "artifacts" / "model_v1")
    assert registry.is_ready
    assert registry.bundle is not None

    sample_path = AI_SERVICE_ROOT / "data" / "sample" / "sample_snapshot.json"
    req = AnalyzeRequest.model_validate_json(sample_path.read_text(encoding="utf-8"))

    built = SupplyChainGraphBuilder().build(req.snapshot)
    df, contexts = extract_features_from_graph(built)
    predictor = ModelPredictor(registry.bundle)

    preds_run1 = predictor.predict(df, contexts)
    preds_run2 = predictor.predict(df, contexts)

    assert len(preds_run1) > 0
    assert [p.fingerprint for p in preds_run1] == [p.fingerprint for p in preds_run2]

    for pred in preds_run1:
        assert 0.0 <= pred.anomaly_score <= 1.0
        assert np.isfinite(pred.anomaly_score)
        assert pred.severity in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
        assert pred.score_semantics == "normalized_anomaly_score_not_probability"
        assert len(pred.contributing_features) > 0


def test_empty_input_returns_empty_predictions():
    registry = ModelRegistry()
    assert registry.load(AI_SERVICE_ROOT / "artifacts" / "model_v1")
    assert registry.bundle is not None

    built = SupplyChainGraphBuilder().build(SupplyChainSnapshot())
    df, contexts = extract_features_from_graph(built)
    assert df.empty
    preds = ModelPredictor(registry.bundle).predict(df, contexts)
    assert preds == []


def test_missing_artifact_sets_not_ready(tmp_path: Path):
    registry = ModelRegistry()
    loaded = registry.load(tmp_path / "nonexistent")
    assert not loaded
    assert not registry.is_ready
