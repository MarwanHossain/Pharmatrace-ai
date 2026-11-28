"""End-to-end training & comparative evaluation runner for PharmaTrace AI."""

from __future__ import annotations

import json
from pathlib import Path

from training.dataset.generator import generate_synthetic_dataset
from training.experiments.baseline.train_baseline import run_baseline_experiment
from training.experiments.graph_enhanced.train_graph_enhanced import run_graph_enhanced_experiment


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "data" / "generated"
    artifact_dir = root / "artifacts" / "model_v1"

    dataset = generate_synthetic_dataset(
        n_packages=2400,
        anomaly_rate=0.16,
        seed=42,
        output_dir=data_dir,
    )

    packages_df = dataset["packages"]
    events_df = dataset["events"]
    organizations = dataset["organizations"]

    baseline_res = run_baseline_experiment(packages_df, events_df, artifact_dir=artifact_dir, seed=42)
    graph_res = run_graph_enhanced_experiment(
        packages_df, events_df, organizations, artifact_dir=artifact_dir, seed=42
    )

    summary = {
        "dataset_metadata": dataset["metadata"],
        "models": {
            "baseline_isolation_forest": baseline_res,
            "graph_enhanced_isolation_forest": graph_res["graph_isolation_forest"],
            "graph_enhanced_hybrid": graph_res["graph_hybrid"],
        },
    }

    artifact_dir.mkdir(parents=True, exist_ok=True)
    with open(artifact_dir / "experiment_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("=== EXPERIMENT COMPARISON (TEST SET) ===")
    for key, m in summary["models"].items():
        tm = m["test_metrics"]
        print(
            f"{m['model_name']}: "
            f"Precision={tm['precision']:.4f}, Recall={tm['recall']:.4f}, "
            f"F1={tm['f1']:.4f}, ROC-AUC={tm['roc_auc']:.4f}, PR-AUC={tm['pr_auc']:.4f}"
        )


if __name__ == "__main__":
    main()
