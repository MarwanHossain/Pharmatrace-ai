"""Explainable anomaly inference and prediction formatting."""

from datetime import datetime, timezone
import hashlib
import numpy as np
import pandas as pd

from app.graph.features import (
    GRAPH_ONLY_FEATURE_NAMES,
    TRANSACTION_FEATURE_NAMES,
    ExtractedPackageContext,
)
from app.models.loader import LoadedModelBundle
from app.schemas.response import (
    AnomalyPrediction,
    ContributingFeature,
    PredictionEvidence,
    PredictionSubject,
    SeverityLevel,
)


FEATURE_DESCRIPTIONS: dict[str, str] = {
    "verify_count": "Elevated number of public verification checks recorded for this package.",
    "verify_burst_rate": "High verification frequency relative to the package's observed lifecycle span.",
    "event_count": "Unusual total traceability event count along the package journey.",
    "dispatch_count": "Unusual number of dispatch events associated with the package.",
    "receive_accepted_count": "Unusual number of accepted receiving events.",
    "discrepancy_event_count": "Recorded missing, damaged, or rejected receiving discrepancies.",
    "dispatch_receive_imbalance": "Mismatch between dispatch events and accepted receiving confirmations.",
    "is_government_allocation": "Package belongs to a government-allocated medicine batch.",
    "mean_transit_hours": "Average inter-organization transit duration deviates from typical logistics timing.",
    "min_transit_hours": "Exceptionally short hop transit time between organizations.",
    "max_transit_hours": "Unusually prolonged hop transit duration between organizations.",
    "terminal_anomaly_status": "Package currently holds a quarantined, missing, or rejected status.",
    "custodian_betweenness_centrality": "Current custodian organization sits on a high-centrality bridge in the supply-chain graph.",
    "max_path_betweenness_centrality": "Package path passes through a high-centrality intermediary node.",
    "org_path_length": "Unusual number of distinct organizations in the custody chain.",
    "unexpected_tier_transitions": "Graph edges indicate transfers bypassing or reversing expected supply-chain tiers.",
    "has_cycle_or_reverse_flow": "Supply-chain graph shows a cyclic or reverse-tier transfer path.",
    "missing_upstream_custody_chain": "Downstream custodian holds the package without prior upstream dispatch/receipt events.",
    "gov_commercial_graph_mismatch": "Government-allocated package is linked in the graph to a private commercial or unintended pharmacy.",
    "path_edge_discrepancy_rate": "Traversed organization-to-organization corridors show elevated historical discrepancy rates.",
    "ego_neighbor_anomaly_signal": "Connected packages sharing the same shipments or intermediaries exhibit anomalous patterns.",
    "org_reciprocity_cycle_score": "Involved organizations participate in reciprocal two-way transfers unusual for a forward supply DAG.",
    "org_out_in_degree_ratio": "An intermediary node along the path shows an atypical outgoing-to-incoming degree ratio.",
}


def map_score_to_severity(score: float) -> SeverityLevel:
    """Map normalized [0, 1] anomaly score to documented discrete severity levels."""
    if score >= 0.86:
        return "CRITICAL"
    if score >= 0.72:
        return "HIGH"
    if score >= 0.55:
        return "MEDIUM"
    return "LOW"


def _classify_anomaly(ctx: ExtractedPackageContext) -> tuple[str, str, str, str, str]:
    """Derive grounded anomaly category, suggested M9 alert type, title, summary, and explanation."""
    hints = ctx.anomaly_hints
    pkg = ctx.package_ref

    if hints["gov_mismatch"]:
        return (
            "SUSPICIOUS_GOVERNMENT_DISTRIBUTION",
            "GOVERNMENT_DIVERSION_INDICATOR",
            "Unusual government-allocated package movement",
            f"Government-allocated package {pkg} is connected to a commercial or unintended destination.",
            (
                f"Graph and allocation analysis indicates package {pkg} carries a GOVERNMENT allocation "
                "but appears in custody of or routed through a private commercial or non-designated organization."
            ),
        )

    if hints["missing_upstream"] or int(hints["unexpected_tier_transitions"]) > 0:
        return (
            "ABNORMAL_CUSTODY_GRAPH",
            "BROKEN_CUSTODY_HISTORY",
            "Irregular supply-chain custody structure",
            f"Package {pkg} exhibits an unexpected custody path or missing upstream handoffs.",
            (
                f"Supply-chain graph traversal for package {pkg} detected unexpected tier transitions "
                "or downstream custody lacking documented upstream dispatch and receiving events."
            ),
        )

    if float(hints["org_reciprocity_cycle_score"]) > 0 or float(hints["ego_neighbor_anomaly_signal"]) >= 0.25:
        return (
            "SUSPICIOUS_ORGANIZATION_CLUSTER",
            "SHADOW_DIVERSION_RISK",
            "Package linked to anomalous organization cluster",
            f"Package {pkg} traverses tightly coupled intermediaries with elevated neighborhood anomalies.",
            (
                f"Neighborhood and reciprocity analysis in the supply-chain graph found package {pkg} moving "
                "across organizations exhibiting reciprocal transfer loops or elevated discrepancy density."
            ),
        )

    if float(hints["discrepancy_event_count"]) > 0 or float(hints["path_edge_discrepancy_rate"]) > 0.15:
        return (
            "SHIPMENT_DISCREPANCY_PATTERN",
            "SHIPMENT_QUANTITY_DISCREPANCY",
            "Suspicious shipment discrepancy pattern",
            f"Package {pkg} is associated with receiving discrepancies or high-shrinkage corridors.",
            (
                f"Traceability events and shipment corridor statistics for package {pkg} indicate "
                "missing/rejected receiving outcomes or transit along an elevated-discrepancy link."
            ),
        )

    if float(hints["verify_count"]) >= 4:
        return (
            "SUSPICIOUS_DUPLICATE_VERIFICATION",
            "UNUSUAL_VERIFICATION_PATTERN",
            "Abnormal public verification pattern",
            f"Package {pkg} shows elevated verification frequency relative to its lifecycle.",
            (
                f"Package {pkg} accumulated {int(float(hints['verify_count']))} verification checks, "
                "exceeding typical baseline verification patterns in the supply-chain model."
            ),
        )

    return (
        "ABNORMAL_TRANSIT_BEHAVIOR",
        "UNAUTHORIZED_CUSTODY_ACTIVITY",
        "Anomalous transit timing or behavioral profile",
        f"Package {pkg} shows irregular transit timing or multi-feature supply-chain behavior.",
        (
            f"The graph-enhanced Isolation Forest model flagged package {pkg} due to atypical "
            "transit durations or multi-feature deviations from normal supply-chain behavior."
        ),
    )


def _compute_fingerprint(
    anomaly_type: str,
    pkg_ref: str,
    org_refs: list[str],
    ship_refs: list[str],
) -> str:
    raw = "|".join(
        [
            anomaly_type,
            "package",
            pkg_ref,
            ",".join(sorted(set(org_refs))),
            ",".join(sorted(set(ship_refs))),
        ]
    )
    return "fp-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


class ModelPredictor:
    """Runs trained IsolationForest inference and builds grounded explanations."""

    def __init__(self, bundle: LoadedModelBundle) -> None:
        self.bundle = bundle

    def score_all(
        self,
        features_df: pd.DataFrame,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Compute hybrid graph-enhanced scores and transaction-only baseline scores in [0, 1]."""
        if features_df.empty:
            return np.array([], dtype=float), np.array([], dtype=float)

        if self.bundle.graph_scaler is not None and self.bundle.graph_isolation_forest is not None:
            X_tx = features_df[TRANSACTION_FEATURE_NAMES].to_numpy(dtype=float)
            X_tx_s = self.bundle.scaler.transform(X_tx)
            tx_raw = -self.bundle.isolation_forest.decision_function(X_tx_s)
            tx_denom = max(1e-6, self.bundle.score_max - self.bundle.score_min)
            tx_scores = np.clip((tx_raw - self.bundle.score_min) / tx_denom, 0.0, 1.0)

            X_gr = features_df[GRAPH_ONLY_FEATURE_NAMES].to_numpy(dtype=float)
            X_gr_s = self.bundle.graph_scaler.transform(X_gr)
            gr_raw = -self.bundle.graph_isolation_forest.decision_function(X_gr_s)
            gr_denom = max(1e-6, self.bundle.graph_score_max - self.bundle.graph_score_min)
            gr_scores = np.clip((gr_raw - self.bundle.graph_score_min) / gr_denom, 0.0, 1.0)

            dual_if_scores = np.maximum(tx_scores, gr_scores)
            if self.bundle.rf_scaler is not None and self.bundle.rf_model is not None:
                X_full = features_df[self.bundle.feature_names].to_numpy(dtype=float)
                X_full_s = self.bundle.rf_scaler.transform(X_full)
                rf_scores = self.bundle.rf_model.predict_proba(X_full_s)[:, 1]
                w = self.bundle.rf_weight
                scores = w * rf_scores + (1.0 - w) * dual_if_scores
            else:
                scores = dual_if_scores
        else:
            X = features_df[self.bundle.feature_names].to_numpy(dtype=float)
            X_scaled = self.bundle.scaler.transform(X)
            raw_decision = self.bundle.isolation_forest.decision_function(X_scaled)
            raw_anomaly = -raw_decision
            denom = max(1e-6, self.bundle.score_max - self.bundle.score_min)
            scores = np.clip((raw_anomaly - self.bundle.score_min) / denom, 0.0, 1.0)
            tx_scores = scores

        if self.bundle.baseline_rf_scaler is not None and self.bundle.baseline_rf_model is not None:
            X_base = features_df[TRANSACTION_FEATURE_NAMES].to_numpy(dtype=float)
            X_base_s = self.bundle.baseline_rf_scaler.transform(X_base)
            baseline_scores = self.bundle.baseline_rf_model.predict_proba(X_base_s)[:, 1]
        else:
            baseline_scores = tx_scores

        return scores, baseline_scores

    def predict(
        self,
        features_df: pd.DataFrame,
        contexts: list[ExtractedPackageContext],
        score_threshold: float | None = None,
    ) -> list[AnomalyPrediction]:
        if features_df.empty or not contexts:
            return []

        threshold = (
            float(score_threshold)
            if score_threshold is not None
            else self.bundle.default_threshold
        )

        scores, _ = self.score_all(features_df)

        now_dt = datetime.now(timezone.utc)
        predictions: list[AnomalyPrediction] = []

        for idx, ctx in enumerate(contexts):
            score = round(float(scores[idx]), 4)
            if score < threshold:
                continue

            anomaly_type, suggested_alert_type, title, summary, explanation = _classify_anomaly(ctx)
            severity = map_score_to_severity(score)
            contributors = self._top_contributors(ctx.feature_row)
            fingerprint = _compute_fingerprint(
                anomaly_type,
                ctx.package_ref,
                ctx.involved_orgs,
                ctx.involved_shipments,
            )

            predictions.append(
                AnomalyPrediction(
                    fingerprint=fingerprint,
                    anomaly_type=anomaly_type,
                    suggested_alert_type=suggested_alert_type,
                    subject=PredictionSubject(entity_type="package", entity_ref=ctx.package_ref),
                    anomaly_score=score,
                    score_semantics=self.bundle.score_semantics,
                    severity=severity,
                    title=title,
                    summary=summary,
                    explanation=explanation,
                    evidence=PredictionEvidence(
                        package_refs=[ctx.package_ref],
                        organization_refs=ctx.involved_orgs,
                        shipment_refs=ctx.involved_shipments,
                        event_refs=ctx.involved_events,
                    ),
                    contributing_features=contributors,
                    created_at=now_dt,
                )
            )

        predictions.sort(key=lambda p: p.anomaly_score, reverse=True)
        return predictions

    def _top_contributors(self, row: dict[str, float], top_k: int = 4) -> list[ContributingFeature]:
        deviations: list[tuple[str, float]] = []
        for fname in self.bundle.feature_names:
            val = float(row.get(fname, 0.0))
            med = float(self.bundle.feature_medians.get(fname, 0.0))
            std = max(1e-4, float(self.bundle.feature_stds.get(fname, 1.0)))

            # For min_transit_hours, near-zero non-zero values (< 1h) are also anomalous
            if fname == "min_transit_hours" and 0.0 < val < 1.0:
                z = max(abs(val - med) / std, 3.5)
            else:
                z = abs(val - med) / std
            if val == 0.0 and med == 0.0:
                z = 0.0
            if z > 0.25:
                deviations.append((fname, z))

        deviations.sort(key=lambda x: x[1], reverse=True)
        selected = deviations[:top_k]
        if not selected:
            return []

        max_z = max(z for _, z in selected)
        result: list[ContributingFeature] = []
        for fname, z in selected:
            contrib = round(min(1.0, max(0.05, z / max(max_z, 1.0))), 3)
            result.append(
                ContributingFeature(
                    name=fname,
                    contribution=contrib,
                    description=FEATURE_DESCRIPTIONS.get(
                        fname, f"Observed deviation in feature {fname}."
                    ),
                )
            )
        return result
