"""Transaction-only feature extraction for baseline and graph-enhanced models.

Shared between offline training and live FastAPI inference to prevent train-serve skew.
Zero target/anomaly label leakage.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

TRANSACTION_FEATURE_COLUMNS = [
    "verify_count",
    "qty_discrepancy",
    "qty_discrepancy_ratio",
    "event_count",
    "ship_event_count",
    "receive_event_count",
    "public_verify_event_count",
    "unique_actors_count",
    "total_span_hours",
    "mean_inter_event_hours",
    "is_government_stock",
    "is_quarantined_or_missing",
    "days_to_expiry",
]


def _parse_ts(val: Any) -> datetime | None:
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except ValueError:
        return None


def extract_package_transaction_features(
    pkg: dict[str, Any],
    pkg_events: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute transaction-only numerical features for a single package."""
    verify_count = float(pkg.get("verify_count") or 0)
    expected_qty = float(pkg.get("expected_qty") or 0)
    received_qty = float(pkg.get("received_qty") if pkg.get("received_qty") is not None else expected_qty)
    qty_discrepancy = max(0.0, expected_qty - received_qty)
    qty_discrepancy_ratio = qty_discrepancy / max(expected_qty, 1.0)

    event_count = float(len(pkg_events))
    ship_count = sum(1 for e in pkg_events if str(e.get("event_type", "")).upper() == "SHIPPED")
    recv_count = sum(1 for e in pkg_events if str(e.get("event_type", "")).upper() == "RECEIVED")
    pub_count = sum(1 for e in pkg_events if str(e.get("event_type", "")).upper() == "PUBLIC_VERIFIED")
    actors = {e.get("actor_org_id") for e in pkg_events if e.get("actor_org_id")}

    timestamps = sorted(t for t in (_parse_ts(e.get("created_at")) for e in pkg_events) if t is not None)
    if len(timestamps) >= 2:
        total_span_hours = max(0.0, (timestamps[-1] - timestamps[0]).total_seconds() / 3600.0)
        diffs = [
            (timestamps[i + 1] - timestamps[i]).total_seconds() / 3600.0
            for i in range(len(timestamps) - 1)
        ]
        mean_inter_event_hours = float(np.mean(diffs))
    else:
        total_span_hours = 0.0
        mean_inter_event_hours = 0.0

    alloc = str(pkg.get("allocation_type") or "COMMERCIAL").upper()
    status = str(pkg.get("status") or "in_custody").lower()
    days_to_expiry = float(pkg.get("days_to_expiry") if pkg.get("days_to_expiry") is not None else 365.0)

    return {
        "verify_count": verify_count,
        "qty_discrepancy": qty_discrepancy,
        "qty_discrepancy_ratio": qty_discrepancy_ratio,
        "event_count": event_count,
        "ship_event_count": float(ship_count),
        "receive_event_count": float(recv_count),
        "public_verify_event_count": float(pub_count),
        "unique_actors_count": float(len(actors)),
        "total_span_hours": total_span_hours,
        "mean_inter_event_hours": mean_inter_event_hours,
        "is_government_stock": 1.0 if alloc == "GOVERNMENT" else 0.0,
        "is_quarantined_or_missing": 1.0 if status in ("quarantined", "missing", "rejected") else 0.0,
        "days_to_expiry": days_to_expiry,
    }


def extract_transaction_features_df(
    packages_df: pd.DataFrame,
    events_df: pd.DataFrame,
) -> pd.DataFrame:
    """Vectorized/grouped transaction feature extraction for a dataset of packages."""
    events_by_serial: dict[str, list[dict[str, Any]]] = {}
    for rec in events_df.to_dict(orient="records"):
        events_by_serial.setdefault(str(rec["serial"]), []).append(rec)

    rows: list[dict[str, float]] = []
    for pkg in packages_df.to_dict(orient="records"):
        serial = str(pkg["serial"])
        rows.append(extract_package_transaction_features(pkg, events_by_serial.get(serial, [])))

    df = pd.DataFrame(rows, columns=TRANSACTION_FEATURE_COLUMNS)
    df.index = packages_df.index
    return df
