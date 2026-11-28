"""Explainability and reason-code generation for anomaly predictions."""

from __future__ import annotations

from app.schemas.scoring import SignalExplanation


def generate_signal_explanations(features: dict[str, float]) -> list[SignalExplanation]:
    """Generate human-readable risk signals from computed transaction and graph features."""
    signals: list[SignalExplanation] = []

    if features.get("verify_count", 0.0) >= 3.0:
        vc = features["verify_count"]
        signals.append(
            SignalExplanation(
                code="HIGH_VERIFY_FREQUENCY",
                label="Repeated Public Verification Scans",
                severity="CRITICAL" if vc >= 5 else "HIGH",
                feature_name="verify_count",
                feature_value=vc,
                description=f"Package recorded {int(vc)} verification scans, exceeding normal single-scan expectation.",
            )
        )

    if features.get("qty_discrepancy", 0.0) > 0.0:
        disc = features["qty_discrepancy"]
        ratio = features.get("qty_discrepancy_ratio", 0.0)
        signals.append(
            SignalExplanation(
                code="SHIPMENT_QTY_SHORTFALL",
                label="Shipment Quantity Discrepancy",
                severity="HIGH" if ratio >= 0.15 else "MEDIUM",
                feature_name="qty_discrepancy",
                feature_value=disc,
                description=f"Received quantity is {disc:.0f} units lower than expected ({ratio * 100:.1f}% shortfall).",
            )
        )

    if features.get("disconnected_custody_components", 1.0) > 1.0:
        comp = features["disconnected_custody_components"]
        signals.append(
            SignalExplanation(
                code="DISCONNECTED_CUSTODY_GRAPH",
                label="Broken Custody Chain",
                severity="HIGH",
                feature_name="disconnected_custody_components",
                feature_value=comp,
                description=f"Custody subgraph has {int(comp)} disconnected components, indicating missing intermediate handoffs.",
            )
        )

    if features.get("tier_skip_count", 0.0) > 0.0:
        skips = features["tier_skip_count"]
        signals.append(
            SignalExplanation(
                code="SUPPLY_TIER_SKIP",
                label="Supply-Chain Tier Bypass",
                severity="HIGH",
                feature_name="tier_skip_count",
                feature_value=skips,
                description=f"Detected {int(skips)} shipment edge(s) bypassing expected intermediate distribution tiers.",
            )
        )

    if features.get("reverse_tier_flow", 0.0) > 0.0 or features.get("cycle_detected", 0.0) > 0.0:
        signals.append(
            SignalExplanation(
                code="REVERSE_OR_CYCLIC_FLOW",
                label="Reverse or Cyclic Custody Flow",
                severity="HIGH",
                feature_name="reverse_tier_flow",
                feature_value=max(features.get("reverse_tier_flow", 0.0), features.get("cycle_detected", 0.0)),
                description="Custody path exhibits backward tier movement or cyclic organization transfers.",
            )
        )

    if features.get("govt_to_commercial_edge", 0.0) > 0.0:
        signals.append(
            SignalExplanation(
                code="GOVT_STOCK_DIVERSION_EDGE",
                label="Government-to-Commercial Diversion Path",
                severity="CRITICAL",
                feature_name="govt_to_commercial_edge",
                feature_value=features["govt_to_commercial_edge"],
                description="Custody graph contains a transfer from a government facility to a commercial entity.",
            )
        )

    if features.get("unlicensed_actor_edge", 0.0) > 0.0:
        signals.append(
            SignalExplanation(
                code="UNLICENSED_CUSTODY_ACTOR",
                label="Unlicensed or Inactive Actor in Custody",
                severity="CRITICAL",
                feature_name="unlicensed_actor_edge",
                feature_value=features["unlicensed_actor_edge"],
                description="Custody chain involves an organization without an active license.",
            )
        )

    if features.get("is_quarantined_or_missing", 0.0) > 0.0:
        signals.append(
            SignalExplanation(
                code="FLAGGED_PACKAGE_STATUS",
                label="Quarantined / Missing / Rejected Status",
                severity="HIGH",
                feature_name="is_quarantined_or_missing",
                feature_value=1.0,
                description="Package is currently marked quarantined, missing, or rejected in registry.",
            )
        )

    if not signals and features.get("mean_edge_rarity", 0.0) >= 0.45:
        signals.append(
            SignalExplanation(
                code="RARE_TRANSFER_ROUTE",
                label="Uncommon Supply-Chain Transfer Route",
                severity="LOW",
                feature_name="mean_edge_rarity",
                feature_value=round(features["mean_edge_rarity"], 3),
                description="Transfer pair has low historical support in the reference supply-chain graph.",
            )
        )

    return signals
