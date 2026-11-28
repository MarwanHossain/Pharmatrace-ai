"""Model B: Graph-Enhanced Anomaly Detection Experiments (Transaction + NetworkX Graph Features)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from training.evaluation.metrics import compute_classification_metrics
from training.preprocessing.features import (
    TRANSACTION_FEATURE_COLUMNS,
    extract_transaction_features_df,
)
from training.preprocessing.graph_features import (
    GRAPH_FEATURE_COLUMNS,
    extract_graph_features_df,
)

ALL_GRAPH_ENHANCED_COLUMNS = TRANSACTION_FEATURE_COLUMNS + GRAPH_FEATURE_COLUMNS


def run_graph_enhanced_experiment(
    packages_df: pd.DataFrame,
    events_df: pd.DataFrame,
    organizations: list[dict[str, Any]],
    artifact_dir: str | Path | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Train and evaluate Graph-Enhanced Isolation Forest and Hybrid Graph-RF models."""
    splits = packages_df["split"].to_numpy()
    train_mask = splits == "train"
    val_mask = splits == "val"
    test_mask = splits == "test"

    train_serials = set(packages_df.loc[train_mask, "serial"].astype(str))
    train_events_df = events_df[events_df["serial"].astype(str).isin(train_serials)]

    X_tx = extract_transaction_features_df(packages_df, events_df)
    X_graph, ref_graph = extract_graph_features_df(
        packages_df,
        events_df,
        organizations,
        reference_events_df=train_events_df,
    )
    X_all = pd.concat([X_tx, X_graph], axis=1)[ALL_GRAPH_ENHANCED_COLUMNS]
    y_all = packages_df["is_anomaly"].to_numpy()

    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_all.loc[train_mask])
    X_val = scaler.transform(X_all.loc[val_mask])
    X_test = scaler.transform(X_all.loc[test_mask])

    # 1. Unsupervised Graph-Enhanced Isolation Forest (apples-to-apples with Model A)
    contamination = float(np.clip(y_all[train_mask].mean(), 0.05, 0.35))
    iso_model = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        random_state=seed,
        n_jobs=-1,
    )
    iso_model.fit(X_train)

    raw_train = -iso_model.decision_function(X_train)
    scale_bound = float(max(abs(np.percentile(raw_train, 5)), abs(np.percentile(raw_train, 99)), 1e-6))

    def iso_to_prob(X_scaled: np.ndarray) -> np.ndarray:
        raw = -iso_model.decision_function(X_scaled)
        return np.clip(0.5 + raw / (2.0 * scale_bound), 0.0, 1.0)

    iso_val_scores = iso_to_prob(X_val)
    iso_test_scores = iso_to_prob(X_test)

    iso_val_metrics = compute_classification_metrics(
        y_all[val_mask],
        iso_val_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[val_mask, "anomaly_type"],
    )
    iso_test_metrics = compute_classification_metrics(
        y_all[test_mask],
        iso_test_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[test_mask, "anomaly_type"],
    )

    # 2. Supervised Graph-Enhanced Random Forest (production calibrated scorer)
    rf_model = RandomForestClassifier(
        n_estimators=200,
        max_depth=14,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )
    rf_model.fit(X_train, y_all[train_mask])

    rf_val_scores = rf_model.predict_proba(X_val)[:, 1]
    rf_test_scores = rf_model.predict_proba(X_test)[:, 1]

    # Hybrid ensemble score (0.75 RF probability + 0.25 Isolation Forest anomaly score)
    hybrid_val_scores = 0.75 * rf_val_scores + 0.25 * iso_val_scores
    hybrid_test_scores = 0.75 * rf_test_scores + 0.25 * iso_test_scores

    hybrid_val_metrics = compute_classification_metrics(
        y_all[val_mask],
        hybrid_val_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[val_mask, "anomaly_type"],
    )
    hybrid_test_metrics = compute_classification_metrics(
        y_all[test_mask],
        hybrid_test_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[test_mask, "anomaly_type"],
    )

    feature_importances = {
        col: float(imp)
        for col, imp in sorted(
            zip(ALL_GRAPH_ENHANCED_COLUMNS, rf_model.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
    }

    if artifact_dir is not None:
        out = Path(artifact_dir)
        out.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "model_name": "graph_enhanced_hybrid",
                "model_version": "1.0.0",
                "feature_columns": ALL_GRAPH_ENHANCED_COLUMNS,
                "transaction_columns": TRANSACTION_FEATURE_COLUMNS,
                "graph_columns": GRAPH_FEATURE_COLUMNS,
                "scaler": scaler,
                "iso_model": iso_model,
                "rf_model": rf_model,
                "scale_bound": scale_bound,
                "reference_graph": ref_graph,
                "organizations": organizations,
                "feature_importances": feature_importances,
                "feature_means": X_all.loc[train_mask].mean().to_dict(),
                "feature_stds": X_all.loc[train_mask].std().replace(0, 1.0).to_dict(),
            },
            out / "graph_enhanced_model.joblib",
        )

    return {
        "graph_isolation_forest": {
            "model_name": "Model B1: Graph-Enhanced Isolation Forest (Transaction + Graph)",
            "n_features": len(ALL_GRAPH_ENHANCED_COLUMNS),
            "val_metrics": iso_val_metrics,
            "test_metrics": iso_test_metrics,
        },
        "graph_hybrid": {
            "model_name": "Model B2: Graph-Enhanced Hybrid Ensemble (RF + Isolation Forest)",
            "n_features": len(ALL_GRAPH_ENHANCED_COLUMNS),
            "val_metrics": hybrid_val_metrics,
            "test_metrics": hybrid_test_metrics,
            "top_features": dict(list(feature_importances.items())[:10]),
        },
    }
