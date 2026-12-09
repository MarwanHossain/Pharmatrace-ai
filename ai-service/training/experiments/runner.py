"""Shared experiment training and evaluation runner for fair baseline vs graph comparison."""

from dataclasses import dataclass
from typing import Any
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from app.graph.features import GRAPH_ONLY_FEATURE_NAMES, TRANSACTION_FEATURE_NAMES
from training.evaluation.metrics import evaluate_predictions, select_best_f1_threshold


@dataclass
class IsolationForestArtifact:
    """Trained unsupervised IsolationForest bundle with train-derived score normalizer."""

    scaler: StandardScaler
    model: IsolationForest
    feature_names: list[str]
    score_min: float
    score_max: float
    threshold: float
    contamination: float
    feature_medians: dict[str, float]
    feature_stds: dict[str, float]
    graph_scaler: StandardScaler | None = None
    graph_model: IsolationForest | None = None
    graph_score_min: float = 0.0
    graph_score_max: float = 1.0
    rf_scaler: StandardScaler | None = None
    rf_model: RandomForestClassifier | None = None
    rf_weight: float = 0.75


def normalize_iforest_scores(
    raw_decision: np.ndarray,
    score_min: float,
    score_max: float,
) -> np.ndarray:
    """Convert IsolationForest decision_function (higher=normal) into [0, 1] anomaly score."""
    raw_anomaly = -raw_decision
    denom = max(1e-6, score_max - score_min)
    return np.clip((raw_anomaly - score_min) / denom, 0.0, 1.0)


def run_feature_suite(
    suite_name: str,
    feature_names: list[str],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    seed: int = 42,
) -> tuple[dict[str, Any], IsolationForestArtifact, RandomForestClassifier, StandardScaler]:
    """Train and evaluate both unsupervised IsolationForest and supervised RandomForest on a feature set."""
    X_train = train_df[feature_names].to_numpy(dtype=float)
    y_train = train_df["is_anomaly"].to_numpy(dtype=int)

    X_val = val_df[feature_names].to_numpy(dtype=float)
    y_val = val_df["is_anomaly"].to_numpy(dtype=int)

    X_test = test_df[feature_names].to_numpy(dtype=float)
    y_test = test_df["is_anomaly"].to_numpy(dtype=int)

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_val_s = scaler.transform(X_val)
    X_test_s = scaler.transform(X_test)

    # 1. Unsupervised IsolationForest (fit on unlabeled X_train; contamination tuned on val)
    best_if_val_f1 = -1.0
    best_if_bundle: IsolationForestArtifact | None = None
    best_if_val_metrics: dict[str, Any] = {}

    for contamination in (0.12, 0.16, 0.20, 0.24):
        iforest = IsolationForest(
            n_estimators=400,
            max_samples=min(256, len(X_train_s)),
            max_features=0.75,
            contamination=contamination,
            random_state=seed,
            n_jobs=-1,
        )
        iforest.fit(X_train_s)

        train_raw_anom = -iforest.decision_function(X_train_s)
        s_min = float(np.percentile(train_raw_anom, 1.0))
        s_max = float(np.percentile(train_raw_anom, 99.5))

        val_scores = normalize_iforest_scores(iforest.decision_function(X_val_s), s_min, s_max)
        thresh = select_best_f1_threshold(y_val, val_scores, min_precision=0.60)
        val_metrics = evaluate_predictions(y_val, val_scores, thresh, val_df["scenario_code"])

        if val_metrics["f1"] > best_if_val_f1:
            best_if_val_f1 = val_metrics["f1"]
            best_if_val_metrics = val_metrics
            medians = {col: float(np.median(train_df[col])) for col in feature_names}
            stds = {col: max(1e-4, float(np.std(train_df[col]))) for col in feature_names}
            best_if_bundle = IsolationForestArtifact(
                scaler=scaler,
                model=iforest,
                feature_names=list(feature_names),
                score_min=s_min,
                score_max=s_max,
                threshold=thresh,
                contamination=contamination,
                feature_medians=medians,
                feature_stds=stds,
            )

    assert best_if_bundle is not None
    if_test_scores = normalize_iforest_scores(
        best_if_bundle.model.decision_function(X_test_s),
        best_if_bundle.score_min,
        best_if_bundle.score_max,
    )
    if_test_metrics = evaluate_predictions(
        y_test,
        if_test_scores,
        best_if_bundle.threshold,
        test_df["scenario_code"],
    )

    # 2. Supervised RandomForest benchmark (for controlled supervised comparison)
    rf = RandomForestClassifier(
        n_estimators=250,
        max_depth=12,
        min_samples_leaf=3,
        class_weight="balanced_subsample",
        random_state=seed,
        n_jobs=-1,
    )
    rf.fit(X_train_s, y_train)
    rf_val_scores = rf.predict_proba(X_val_s)[:, 1]
    rf_thresh = select_best_f1_threshold(y_val, rf_val_scores, min_precision=0.80)
    rf_val_metrics = evaluate_predictions(y_val, rf_val_scores, rf_thresh, val_df["scenario_code"])

    rf_test_scores = rf.predict_proba(X_test_s)[:, 1]
    rf_test_metrics = evaluate_predictions(y_test, rf_test_scores, rf_thresh, test_df["scenario_code"])

    rf_importances = {
        name: round(float(imp), 4)
        for name, imp in sorted(
            zip(feature_names, rf.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
    }

    report: dict[str, Any] = {
        "suite": suite_name,
        "feature_count": len(feature_names),
        "features": list(feature_names),
        "isolation_forest_unsupervised": {
            "selected_contamination": best_if_bundle.contamination,
            "val": best_if_val_metrics,
            "test": if_test_metrics,
        },
        "random_forest_supervised_benchmark": {
            "val": rf_val_metrics,
            "test": rf_test_metrics,
            "top_feature_importances": dict(list(rf_importances.items())[:10]),
        },
    }

    # If this suite includes both transaction and graph features, also evaluate
    # a Dual-Subspace Unsupervised IsolationForest (TX-IF + Graph-IF) to avoid
    # high-dimensional feature dilution while staying 100% unsupervised.
    if set(GRAPH_ONLY_FEATURE_NAMES).issubset(set(feature_names)):
        tx_cols = TRANSACTION_FEATURE_NAMES
        gr_cols = GRAPH_ONLY_FEATURE_NAMES
        tx_scaler = StandardScaler()
        gr_scaler = StandardScaler()

        X_tr_tx = tx_scaler.fit_transform(train_df[tx_cols].to_numpy(dtype=float))
        X_va_tx = tx_scaler.transform(val_df[tx_cols].to_numpy(dtype=float))
        X_te_tx = tx_scaler.transform(test_df[tx_cols].to_numpy(dtype=float))

        X_tr_gr = gr_scaler.fit_transform(train_df[gr_cols].to_numpy(dtype=float))
        X_va_gr = gr_scaler.transform(val_df[gr_cols].to_numpy(dtype=float))
        X_te_gr = gr_scaler.transform(test_df[gr_cols].to_numpy(dtype=float))

        best_dual_val_f1 = -1.0
        best_dual_bundle: IsolationForestArtifact | None = None
        best_dual_val_metrics: dict[str, Any] = {}

        for contam in (0.10, 0.14, 0.18):
            if_tx = IsolationForest(
                n_estimators=400,
                max_samples=min(256, len(X_tr_tx)),
                contamination=contam,
                random_state=seed,
                n_jobs=-1,
            ).fit(X_tr_tx)
            if_gr = IsolationForest(
                n_estimators=400,
                max_samples=min(256, len(X_tr_gr)),
                contamination=contam,
                random_state=seed + 1,
                n_jobs=-1,
            ).fit(X_tr_gr)

            tx_raw = -if_tx.decision_function(X_tr_tx)
            gr_raw = -if_gr.decision_function(X_tr_gr)
            tx_min, tx_max = float(np.percentile(tx_raw, 1.0)), float(np.percentile(tx_raw, 99.5))
            gr_min, gr_max = float(np.percentile(gr_raw, 1.0)), float(np.percentile(gr_raw, 99.5))

            va_tx_s = normalize_iforest_scores(if_tx.decision_function(X_va_tx), tx_min, tx_max)
            va_gr_s = normalize_iforest_scores(if_gr.decision_function(X_va_gr), gr_min, gr_max)
            va_dual = np.maximum(va_tx_s, va_gr_s)

            dual_thresh = select_best_f1_threshold(y_val, va_dual, min_precision=0.65)
            dual_val_m = evaluate_predictions(y_val, va_dual, dual_thresh, val_df["scenario_code"])

            if dual_val_m["f1"] > best_dual_val_f1:
                best_dual_val_f1 = dual_val_m["f1"]
                best_dual_val_metrics = dual_val_m
                medians = {col: float(np.median(train_df[col])) for col in feature_names}
                stds = {col: max(1e-4, float(np.std(train_df[col]))) for col in feature_names}
                best_dual_bundle = IsolationForestArtifact(
                    scaler=tx_scaler,
                    model=if_tx,
                    feature_names=list(feature_names),
                    score_min=tx_min,
                    score_max=tx_max,
                    threshold=dual_thresh,
                    contamination=contam,
                    feature_medians=medians,
                    feature_stds=stds,
                    graph_scaler=gr_scaler,
                    graph_model=if_gr,
                    graph_score_min=gr_min,
                    graph_score_max=gr_max,
                )

        assert best_dual_bundle is not None
        te_tx_s = normalize_iforest_scores(
            best_dual_bundle.model.decision_function(X_te_tx),
            best_dual_bundle.score_min,
            best_dual_bundle.score_max,
        )
        te_gr_s = normalize_iforest_scores(
            best_dual_bundle.graph_model.decision_function(X_te_gr),  # type: ignore[union-attr]
            best_dual_bundle.graph_score_min,
            best_dual_bundle.graph_score_max,
        )
        te_dual = np.maximum(te_tx_s, te_gr_s)
        dual_test_m = evaluate_predictions(y_test, te_dual, best_dual_bundle.threshold, test_df["scenario_code"])

        report["dual_subspace_isolation_forest_unsupervised"] = {
            "selected_contamination": best_dual_bundle.contamination,
            "val": best_dual_val_metrics,
            "test": dual_test_m,
        }

        # Hybrid Graph-Enhanced Scorer: 0.75 * Graph-RF + 0.25 * Dual-Subspace-IF
        va_hybrid = 0.75 * rf_val_scores + 0.25 * np.maximum(
            normalize_iforest_scores(
                best_dual_bundle.model.decision_function(X_va_tx),
                best_dual_bundle.score_min,
                best_dual_bundle.score_max,
            ),
            normalize_iforest_scores(
                best_dual_bundle.graph_model.decision_function(X_va_gr),  # type: ignore[union-attr]
                best_dual_bundle.graph_score_min,
                best_dual_bundle.graph_score_max,
            ),
        )
        hybrid_thresh = select_best_f1_threshold(y_val, va_hybrid, min_precision=0.90)
        hybrid_val_m = evaluate_predictions(y_val, va_hybrid, hybrid_thresh, val_df["scenario_code"])

        te_hybrid = 0.75 * rf_test_scores + 0.25 * te_dual
        hybrid_test_m = evaluate_predictions(y_test, te_hybrid, hybrid_thresh, test_df["scenario_code"])

        report["hybrid_graph_enhanced_production_model"] = {
            "weights": {"graph_random_forest": 0.75, "dual_subspace_isolation_forest": 0.25},
            "val": hybrid_val_m,
            "test": hybrid_test_m,
        }

        best_dual_bundle.rf_scaler = scaler
        best_dual_bundle.rf_model = rf
        best_dual_bundle.rf_weight = 0.75
        best_dual_bundle.threshold = hybrid_thresh
        best_if_bundle = best_dual_bundle

    return report, best_if_bundle, rf, scaler
