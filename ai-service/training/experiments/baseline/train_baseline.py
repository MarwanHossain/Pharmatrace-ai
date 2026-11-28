"""Model A: Baseline Transaction-Only Isolation Forest Experiment."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from training.evaluation.metrics import compute_classification_metrics
from training.preprocessing.features import (
    TRANSACTION_FEATURE_COLUMNS,
    extract_transaction_features_df,
)


def run_baseline_experiment(
    packages_df: pd.DataFrame,
    events_df: pd.DataFrame,
    artifact_dir: str | Path | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Train and evaluate the transaction-only Isolation Forest baseline."""
    X_all = extract_transaction_features_df(packages_df, events_df)
    y_all = packages_df["is_anomaly"].to_numpy()
    splits = packages_df["split"].to_numpy()

    train_mask = splits == "train"
    val_mask = splits == "val"
    test_mask = splits == "test"

    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_all.loc[train_mask, TRANSACTION_FEATURE_COLUMNS])
    X_val = scaler.transform(X_all.loc[val_mask, TRANSACTION_FEATURE_COLUMNS])
    X_test = scaler.transform(X_all.loc[test_mask, TRANSACTION_FEATURE_COLUMNS])

    contamination = float(np.clip(y_all[train_mask].mean(), 0.05, 0.35))
    model = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(X_train)

    # decision_function: higher = more normal; invert so higher = more anomalous
    raw_train = -model.decision_function(X_train)
    raw_val = -model.decision_function(X_val)
    raw_test = -model.decision_function(X_test)

    # Calibrate raw anomaly score to [0, 1] using train quantiles; threshold at 0.5 corresponds to decision_function == 0
    scale_low = float(np.percentile(raw_train, 5))
    scale_high = float(np.percentile(raw_train, 99))
    denom = max(scale_high - scale_low, 1e-6)

    def to_prob(raw: np.ndarray) -> np.ndarray:
        # Shift so raw==0 maps near 0.5
        return np.clip(0.5 + raw / (2.0 * max(abs(scale_low), abs(scale_high), 1e-6)), 0.0, 1.0)

    val_scores = to_prob(raw_val)
    test_scores = to_prob(raw_test)

    val_metrics = compute_classification_metrics(
        y_all[val_mask],
        val_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[val_mask, "anomaly_type"],
    )
    test_metrics = compute_classification_metrics(
        y_all[test_mask],
        test_scores,
        threshold=0.5,
        anomaly_types=packages_df.loc[test_mask, "anomaly_type"],
    )

    if artifact_dir is not None:
        out = Path(artifact_dir)
        out.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "model_name": "baseline_isolation_forest",
                "model_version": "1.0.0",
                "feature_columns": TRANSACTION_FEATURE_COLUMNS,
                "scaler": scaler,
                "model": model,
                "scale_bound": float(max(abs(scale_low), abs(scale_high), 1e-6)),
            },
            out / "baseline_if.joblib",
        )

    return {
        "model_name": "Model A: Baseline Isolation Forest (Transaction-Only)",
        "n_features": len(TRANSACTION_FEATURE_COLUMNS),
        "feature_columns": TRANSACTION_FEATURE_COLUMNS,
        "val_metrics": val_metrics,
        "test_metrics": test_metrics,
        "denom_debug": denom,
    }
