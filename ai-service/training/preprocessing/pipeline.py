
"""Preprocessing pipeline converting snapshot JSON + labels CSV into feature matrices."""

from pathlib import Path

import pandas as pd

from app.graph.builder import BuiltSupplyChainGraph, SupplyChainGraphBuilder
from app.graph.features import ExtractedPackageContext, extract_features_from_graph
from app.schemas.request import AnalyzeRequest


def load_and_featurize_split(
    snapshot_path: Path,
    labels_path: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame | None, BuiltSupplyChainGraph, list[ExtractedPackageContext]]:
    """Load a snapshot, extract graph features, and validate aligned labels."""

    req = AnalyzeRequest.model_validate_json(
        snapshot_path.read_text(encoding="utf-8")
    )

    builder = SupplyChainGraphBuilder()
    built = builder.build(req.snapshot)

    features_df, contexts = extract_features_from_graph(built)

    pkg_refs = [context.package_ref for context in contexts]

    features_df = features_df.copy()
    features_df.insert(0, "package_ref", pkg_refs)

    if labels_path is None:
        return features_df, None, built, contexts

    labels_df = pd.read_csv(labels_path)

    # Validate the expected generated-label schema.
    required_columns = {
        "package_ref",
        "split",
        "scenario_code",
        "scenario_name",
        "is_anomaly",
    }

    missing_columns = required_columns - set(labels_df.columns)

    if missing_columns:
        raise ValueError(
            f"Label file is missing required columns: {sorted(missing_columns)}"
        )

    # Validate package references before joining.
    if features_df["package_ref"].isna().any():
        raise ValueError("Extracted features contain missing package references.")

    if labels_df["package_ref"].isna().any():
        raise ValueError("Label file contains missing package references.")

    features_df["package_ref"] = (
        features_df["package_ref"].astype(str).str.strip()
    )
    labels_df["package_ref"] = (
        labels_df["package_ref"].astype(str).str.strip()
    )

    if features_df["package_ref"].eq("").any():
        raise ValueError("Extracted features contain empty package references.")

    if labels_df["package_ref"].eq("").any():
        raise ValueError("Label file contains empty package references.")

    # Each package must have exactly one feature row and one label row.
    if features_df["package_ref"].duplicated().any():
        raise ValueError("Extracted features contain duplicate package references.")

    if labels_df["package_ref"].duplicated().any():
        raise ValueError("Label file contains duplicate package references.")

    # Ground-truth anomaly labels must be binary.
    labels_df["is_anomaly"] = pd.to_numeric(
        labels_df["is_anomaly"], errors="raise"
    )

    if (
        labels_df["is_anomaly"].isna().any()
        or not labels_df["is_anomaly"].isin([0, 1]).all()
    ):
        raise ValueError("is_anomaly must contain only binary values 0 or 1.")

    labels_df["is_anomaly"] = labels_df["is_anomaly"].astype(int)

    # Prevent silent package loss from an inner join.
    feature_refs = set(features_df["package_ref"])
    label_refs = set(labels_df["package_ref"])

    missing_labels = feature_refs - label_refs
    unmatched_labels = label_refs - feature_refs

    if missing_labels or unmatched_labels:
        raise ValueError(
            "Package/label alignment failed: "
            f"{len(missing_labels)} packages have no labels; "
            f"{len(unmatched_labels)} labels have no matching packages. "
            f"Missing label examples: {sorted(missing_labels)[:5]}. "
            f"Unmatched label examples: {sorted(unmatched_labels)[:5]}."
        )

    # All references are now verified; preserve every feature row.
    merged = features_df.merge(
        labels_df,
        on="package_ref",
        how="left",
        validate="one_to_one",
    )

    if len(merged) != len(features_df):
        raise ValueError(
            "Unexpected row-count change during feature-label alignment."
        )

    return merged, labels_df, built, contexts
