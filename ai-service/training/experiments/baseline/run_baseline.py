"""Experiment 1: Transaction-only baseline evaluation."""

from typing import Any
import pandas as pd

from app.graph.features import TRANSACTION_FEATURE_NAMES
from training.experiments.runner import IsolationForestArtifact, run_feature_suite


def run_baseline_experiment(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    seed: int = 42,
):
    """Run Experiment 1 using only transaction/package-level features (no graph features)."""
    report, if_bundle, rf_model, rf_scaler = run_feature_suite(
        suite_name="experiment_1_transaction_only_baseline",
        feature_names=TRANSACTION_FEATURE_NAMES,
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        seed=seed,
    )
    return report, if_bundle, rf_model, rf_scaler
