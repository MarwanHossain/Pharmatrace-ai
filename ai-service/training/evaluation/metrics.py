"""Evaluation metrics, confusion matrix, and per-scenario breakdown."""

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


def evaluate_predictions(
    y_true: np.ndarray,
    scores: np.ndarray,
    threshold: float,
    scenario_codes: pd.Series | None = None,
) -> dict[str, Any]:
    """Compute classification, ranking, false-positive, and per-scenario metrics."""
    y_pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()

    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    precision = float(precision_score(y_true, y_pred, zero_division=0))
    recall = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    roc_auc = float(roc_auc_score(y_true, scores)) if len(np.unique(y_true)) > 1 else 0.0
    pr_auc = float(average_precision_score(y_true, scores)) if len(np.unique(y_true)) > 1 else 0.0

    per_scenario: dict[str, dict[str, Any]] = {}
    if scenario_codes is not None:
        for sc in sorted(scenario_codes.unique()):
            mask = (scenario_codes == sc).to_numpy()
            sc_true = y_true[mask]
            sc_pred = y_pred[mask]
            sc_scores = scores[mask]
            if sc == "A_NORMAL":
                fp_sc = int((sc_pred == 1).sum())
                per_scenario[sc] = {
                    "count": int(mask.sum()),
                    "false_positives": fp_sc,
                    "false_positive_rate": round(fp_sc / max(1, int(mask.sum())), 4),
                    "mean_score": round(float(np.mean(sc_scores)), 4),
                }
            else:
                tp_sc = int(((sc_pred == 1) & (sc_true == 1)).sum())
                per_scenario[sc] = {
                    "count": int(mask.sum()),
                    "detected": tp_sc,
                    "recall": round(tp_sc / max(1, int(mask.sum())), 4),
                    "mean_score": round(float(np.mean(sc_scores)), 4),
                }

    return {
        "threshold": round(float(threshold), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "false_positive_rate": round(fpr, 4),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "per_scenario": per_scenario,
    }


def select_best_f1_threshold(
    y_val: np.ndarray,
    val_scores: np.ndarray,
    min_precision: float = 0.70,
) -> float:
    """Select an interpretable score threshold on the validation split maximizing F1."""
    candidates = np.linspace(0.25, 0.85, 61)
    best_thresh = 0.50
    best_f1 = -1.0

    for t in candidates:
        y_pred = (val_scores >= t).astype(int)
        prec = precision_score(y_val, y_pred, zero_division=0)
        f1 = f1_score(y_val, y_pred, zero_division=0)
        if prec >= min_precision and f1 > best_f1:
            best_f1 = f1
            best_thresh = float(t)

    if best_f1 < 0:
        for t in candidates:
            y_pred = (val_scores >= t).astype(int)
            f1 = f1_score(y_val, y_pred, zero_division=0)
            if f1 > best_f1:
                best_f1 = f1
                best_thresh = float(t)

    return round(best_thresh, 4)
