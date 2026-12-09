"""End-to-end training, experiment comparison, and artifact serialization script."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import joblib

from training.experiments.baseline.run_baseline import run_baseline_experiment
from training.experiments.graph_enhanced.run_graph_enhanced import run_graph_enhanced_experiment
from training.preprocessing.pipeline import load_and_featurize_split


def train_and_evaluate(ai_root: Path, seed: int = 42) -> dict:
    """Run full preprocessing, baseline vs graph experiments, and save model_v1 artifact."""
    t_start = time.perf_counter()

    gen_dir = ai_root / "data" / "generated"
    proc_dir = ai_root / "data" / "processed"
    eval_dir = ai_root / "training" / "evaluation"
    art_dir = ai_root / "artifacts" / "model_v1"

    proc_dir.mkdir(parents=True, exist_ok=True)
    eval_dir.mkdir(parents=True, exist_ok=True)
    art_dir.mkdir(parents=True, exist_ok=True)

    train_df, _, _, _ = load_and_featurize_split(
        gen_dir / "train_snapshot.json", gen_dir / "train_labels.csv"
    )
    val_df, _, _, _ = load_and_featurize_split(
        gen_dir / "val_snapshot.json", gen_dir / "val_labels.csv"
    )
    test_df, _, _, _ = load_and_featurize_split(
        gen_dir / "test_snapshot.json", gen_dir / "test_labels.csv"
    )

    train_df.to_csv(proc_dir / "train_features.csv", index=False)
    val_df.to_csv(proc_dir / "val_features.csv", index=False)
    test_df.to_csv(proc_dir / "test_features.csv", index=False)

    baseline_report, _, baseline_rf_model, baseline_rf_scaler = run_baseline_experiment(
        train_df, val_df, test_df, seed=seed
    )
    graph_report, graph_if_bundle, _ = run_graph_enhanced_experiment(
        train_df, val_df, test_df, seed=seed
    )

    elapsed_sec = round(time.perf_counter() - t_start, 2)

    artifact_payload = {
        "model_name": "pharmatrace-graph-anomaly-model",
        "model_version": "1.0.0",
        "approach": "hybrid_graph_enhanced_rf_and_dual_iforest",
        "score_semantics": "normalized_anomaly_score_not_probability",
        "scaler": graph_if_bundle.scaler,
        "isolation_forest": graph_if_bundle.model,
        "graph_scaler": graph_if_bundle.graph_scaler,
        "graph_isolation_forest": graph_if_bundle.graph_model,
        "graph_score_min": graph_if_bundle.graph_score_min,
        "graph_score_max": graph_if_bundle.graph_score_max,
        "rf_scaler": graph_if_bundle.rf_scaler,
        "rf_model": graph_if_bundle.rf_model,
        "rf_weight": graph_if_bundle.rf_weight,
        "baseline_rf_scaler": baseline_rf_scaler,
        "baseline_rf_model": baseline_rf_model,
        "feature_names": graph_if_bundle.feature_names,
        "score_min": graph_if_bundle.score_min,
        "score_max": graph_if_bundle.score_max,
        "default_threshold": graph_if_bundle.threshold,
        "contamination": graph_if_bundle.contamination,
        "feature_medians": graph_if_bundle.feature_medians,
        "feature_stds": graph_if_bundle.feature_stds,
    }
    joblib.dump(artifact_payload, art_dir / "model_bundle.joblib")

    metadata = {
        "model_name": "pharmatrace-graph-anomaly-model",
        "model_version": "1.0.0",
        "approach": "hybrid_graph_enhanced_rf_and_dual_iforest",
        "score_semantics": "normalized_anomaly_score_not_probability",
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "training_seed": seed,
        "training_packages": int(len(train_df)),
        "validation_packages": int(len(val_df)),
        "test_packages": int(len(test_df)),
        "feature_names": graph_if_bundle.feature_names,
        "default_threshold": graph_if_bundle.threshold,
        "severity_thresholds": {
            "LOW": [0.0, 0.55],
            "MEDIUM": [0.55, 0.72],
            "HIGH": [0.72, 0.86],
            "CRITICAL": [0.86, 1.0],
        },
        "score_min": round(graph_if_bundle.score_min, 6),
        "score_max": round(graph_if_bundle.score_max, 6),
        "graph_score_min": round(graph_if_bundle.graph_score_min, 6),
        "graph_score_max": round(graph_if_bundle.graph_score_max, 6),
        "contamination": graph_if_bundle.contamination,
        "test_metrics_summary": graph_report.get(
            "hybrid_graph_enhanced_production_model",
            graph_report["isolation_forest_unsupervised"],
        )["test"],
    }
    (art_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    comparison = {
        "generated_at": metadata["trained_at"],
        "seed": seed,
        "pipeline_runtime_seconds": elapsed_sec,
        "experiment_1_baseline": baseline_report,
        "experiment_2_graph_enhanced": graph_report,
    }
    (eval_dir / "experiment_results.json").write_text(
        json.dumps(comparison, indent=2), encoding="utf-8"
    )
    return comparison


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and evaluate PharmaTrace AI models.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    results = train_and_evaluate(root, seed=args.seed)
    print(json.dumps(results, indent=2))
