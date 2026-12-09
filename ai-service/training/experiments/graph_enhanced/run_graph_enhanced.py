"""Experiment 2: Graph-enhanced anomaly detection evaluation."""

from typing import Any
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from app.graph.features import GRAPH_ENHANCED_FEATURE_NAMES
from training.experiments.runner import IsolationForestArtifact, run_feature_suite


def run_graph_enhanced_experiment(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    seed: int = 42,
) -> tuple[dict[str, Any], IsolationForestArtifact, RandomForestClassifier]:
    """Run Experiment 2 combining transaction features and NetworkX graph features."""
    report, if_bundle, rf_model, _ = run_feature_suite(
        suite_name="experiment_2_graph_enhanced",
        feature_names=GRAPH_ENHANCED_FEATURE_NAMES,
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        seed=seed,
    )
    return report, if_bundle, rf_model
