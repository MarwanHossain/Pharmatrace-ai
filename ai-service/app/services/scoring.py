"""Inference scoring service combining baseline and graph-enhanced models."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.models.loader import registry
from app.schemas.scoring import PackageScoreRequest, ScoreResponse
from app.services.explainability import generate_signal_explanations
from training.preprocessing.features import extract_package_transaction_features
from training.preprocessing.graph_features import extract_package_graph_features


def _risk_level_from_score(score: int) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 60:
        return "HIGH"
    if score >= 35:
        return "MEDIUM"
    return "LOW"


def score_package(req: PackageScoreRequest) -> ScoreResponse:
    """Compute baseline and graph-enhanced anomaly scores for a single package."""
    if not registry.is_ready or registry.graph_bundle is None:
        raise RuntimeError("Model artifacts are not loaded.")

    bundle = registry.graph_bundle
    pkg_dict: dict[str, Any] = {
        "serial": req.serial,
        "allocation_type": req.allocation_type,
        "status": req.status,
        "verify_count": req.verify_count,
        "expected_qty": req.expected_qty,
        "received_qty": req.received_qty if req.received_qty is not None else req.expected_qty,
        "days_to_expiry": req.days_to_expiry,
        "custodian_org_id": req.custodian_org_id,
    }
    events_list = [e.model_dump() for e in req.events]
    for e in events_list:
        if not e.get("serial"):
            e["serial"] = req.serial

    # Merge any organizations from request with reference organizations from training
    org_lookup: dict[str, dict[str, Any]] = {
        str(o["id"]): o for o in bundle.get("organizations", [])
    }
    for org in req.organizations:
        org_lookup[str(org.id)] = org.model_dump()

    tx_feats = extract_package_transaction_features(pkg_dict, events_list)
    graph_feats = extract_package_graph_features(
        pkg_dict,
        events_list,
        bundle["reference_graph"],
        org_lookup,
    )
    all_feats = {**tx_feats, **graph_feats}

    feature_cols = bundle["feature_columns"]
    X_df = pd.DataFrame([[all_feats[c] for c in feature_cols]], columns=feature_cols)
    X_scaled = bundle["scaler"].transform(X_df)

    raw_iso = -float(bundle["iso_model"].decision_function(X_scaled)[0])
    iso_prob = float(np.clip(0.5 + raw_iso / (2.0 * bundle["scale_bound"]), 0.0, 1.0))
    rf_prob = float(bundle["rf_model"].predict_proba(X_scaled)[0, 1])
    hybrid_prob = float(np.clip(0.75 * rf_prob + 0.25 * iso_prob, 0.0, 1.0))

    # Baseline transaction-only score for comparison
    baseline_score = 0
    if registry.baseline_bundle is not None:
        base = registry.baseline_bundle
        b_cols = base["feature_columns"]
        X_b_df = pd.DataFrame([[tx_feats[c] for c in b_cols]], columns=b_cols)
        X_b_scaled = base["scaler"].transform(X_b_df)
        raw_b = -float(base["model"].decision_function(X_b_scaled)[0])
        b_prob = float(np.clip(0.5 + raw_b / (2.0 * base["scale_bound"]), 0.0, 1.0))
        baseline_score = int(round(b_prob * 100))

    risk_score = int(round(hybrid_prob * 100))
    signals = generate_signal_explanations(all_feats)

    return ScoreResponse(
        entity_type=req.entity_type,
        entity_id=req.entity_id,
        serial=req.serial,
        risk_score=risk_score,
        raw_probability=round(hybrid_prob, 4),
        baseline_risk_score=baseline_score,
        risk_level=_risk_level_from_score(risk_score),
        is_anomalous_pattern=hybrid_prob >= 0.5,
        model_name=str(bundle.get("model_name", "graph_enhanced_hybrid")),
        model_version=str(bundle.get("model_version", "1.0.0")),
        signals=signals,
        feature_summary={k: round(float(v), 4) for k, v in all_feats.items()},
    )
