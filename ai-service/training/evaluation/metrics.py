"""Evaluation metrics for anomaly detection experiments."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_classification_metrics(
    y_true: np.ndarray,
    y_scores: np.ndarray,
    threshold: float = 0.5,
    anomaly_types: pd.Series | None = None,
) -> dict[str, Any]:
    """Compute binary anomaly detection metrics plus per-anomaly-type recall."""
    y_pred = (y_scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()

    metrics: dict[str, Any] = {
        "threshold": float(threshold),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_scores)) if len(np.unique(y_true)) > 1 else 0.0,
        "pr_auc": float(average_precision_score(y_true, y_scores)) if len(np.unique(y_true)) > 1 else 0.0,
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
    }

    if anomaly_types is not None:
        per_type: dict[str, dict[str, Any]] = {}
        for atype in sorted(anomaly_types.unique()):
            if atype == "NORMAL":
                continue
            mask = (anomaly_types == atype).to_numpy()
            total = int(mask.sum())
            detected = int(y_pred[mask].sum())
            per_type[str(atype)] = {
                "total": total,
                "detected": detected,
                "recall": float(detected / total) if total > 0 else 0.0,
            }
        metrics["per_anomaly_recall"] = per_type

    return metrics
