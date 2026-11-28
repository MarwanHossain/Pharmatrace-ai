"""Unit tests for synthetic data generation and transaction feature extraction."""

from __future__ import annotations

import pandas as pd

from training.dataset.generator import ANOMALY_TYPES, generate_synthetic_dataset
from training.preprocessing.features import (
    TRANSACTION_FEATURE_COLUMNS,
    extract_package_transaction_features,
    extract_transaction_features_df,
)


def test_generator_reproducibility_and_splits() -> None:
    d1 = generate_synthetic_dataset(n_packages=300, anomaly_rate=0.2, seed=42)
    d2 = generate_synthetic_dataset(n_packages=300, anomaly_rate=0.2, seed=42)

    pd.testing.assert_frame_equal(d1["packages"], d2["packages"])
    assert set(d1["packages"]["split"].unique()) == {"train", "val", "test"}
    assert set(d1["packages"]["anomaly_type"].unique()).issubset(set(ANOMALY_TYPES))
    assert abs(d1["metadata"]["anomaly_rate"] - 0.2) < 0.02


def test_transaction_feature_extraction_no_nan() -> None:
    ds = generate_synthetic_dataset(n_packages=120, anomaly_rate=0.2, seed=7)
    feats = extract_transaction_features_df(ds["packages"], ds["events"])
    assert list(feats.columns) == TRANSACTION_FEATURE_COLUMNS
    assert len(feats) == len(ds["packages"])
    assert not feats.isna().any().any()


def test_single_package_transaction_features() -> None:
    pkg = {
        "serial": "SN-TEST-1",
        "verify_count": 6,
        "expected_qty": 50,
        "received_qty": 40,
        "allocation_type": "GOVERNMENT",
        "status": "quarantined",
        "days_to_expiry": 180,
    }
    events = [
        {"event_type": "COMMISSIONED", "actor_org_id": "ORG-MFG-01", "created_at": "2026-09-01T08:00:00+00:00"},
        {"event_type": "SHIPPED", "actor_org_id": "ORG-MFG-01", "target_org_id": "ORG-DST-01", "created_at": "2026-09-01T12:00:00+00:00"},
    ]
    feats = extract_package_transaction_features(pkg, events)
    assert feats["verify_count"] == 6.0
    assert feats["qty_discrepancy"] == 10.0
    assert feats["is_government_stock"] == 1.0
    assert feats["is_quarantined_or_missing"] == 1.0
    assert feats["total_span_hours"] == 4.0
