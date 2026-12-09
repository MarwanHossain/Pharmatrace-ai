"""Transaction-only and graph-enhanced feature extraction for PharmaTrace AI."""

from dataclasses import dataclass
import numpy as np
import pandas as pd

from app.graph.builder import (
    BuiltSupplyChainGraph,
    DISCREPANCY_EVENT_TYPES,
    DISPATCH_TYPES,
    RECEIVE_ACCEPTED_TYPES,
    is_unexpected_tier_transition,
)
from app.schemas.request import PackageInput, TraceabilityEventInput


TRANSACTION_FEATURE_NAMES: list[str] = [
    "verify_count",
    "verify_burst_rate",
    "event_count",
    "dispatch_count",
    "receive_accepted_count",
    "discrepancy_event_count",
    "dispatch_receive_imbalance",
    "is_government_allocation",
    "mean_transit_hours",
    "min_transit_hours",
    "max_transit_hours",
    "terminal_anomaly_status",
]

GRAPH_ONLY_FEATURE_NAMES: list[str] = [
    "custodian_betweenness_centrality",
    "max_path_betweenness_centrality",
    "org_path_length",
    "unexpected_tier_transitions",
    "has_cycle_or_reverse_flow",
    "missing_upstream_custody_chain",
    "gov_commercial_graph_mismatch",
    "path_edge_discrepancy_rate",
    "ego_neighbor_anomaly_signal",
    "org_reciprocity_cycle_score",
    "org_out_in_degree_ratio",
]

GRAPH_ENHANCED_FEATURE_NAMES: list[str] = TRANSACTION_FEATURE_NAMES + GRAPH_ONLY_FEATURE_NAMES


@dataclass
class ExtractedPackageContext:
    """Feature vectors plus grounded metadata for explainability."""

    package_ref: str
    feature_row: dict[str, float]
    involved_orgs: list[str]
    involved_shipments: list[str]
    involved_events: list[str]
    anomaly_hints: dict[str, bool | float | str]


def extract_features_from_graph(built: BuiltSupplyChainGraph) -> tuple[pd.DataFrame, list[ExtractedPackageContext]]:
    """Extract aligned transaction + graph features for every package in the snapshot."""
    rows: list[dict[str, float]] = []
    contexts: list[ExtractedPackageContext] = []

    for pkg_ref, pkg in built.packages_by_ref.items():
        ctx = _extract_single_package(pkg, built)
        rows.append(ctx.feature_row)
        contexts.append(ctx)

    if not rows:
        df = pd.DataFrame(columns=GRAPH_ENHANCED_FEATURE_NAMES, dtype=float)
        return df, []

    df = pd.DataFrame(rows, columns=GRAPH_ENHANCED_FEATURE_NAMES).astype(float)
    df = df.replace([np.inf, -np.inf], 0.0).fillna(0.0)
    return df, contexts


def _extract_single_package(pkg: PackageInput, built: BuiltSupplyChainGraph) -> ExtractedPackageContext:
    events = built.events_by_package.get(pkg.package_ref, [])
    sp_records = built.shipment_pkgs_by_package.get(pkg.package_ref, [])
    alloc = (
        built.allocations_by_ref.get(pkg.government_allocation_ref)
        if pkg.government_allocation_ref
        else built.allocations_by_batch.get(pkg.batch_ref)
    )

    event_count = float(len(events))
    dispatch_count = float(sum(1 for e in events if e.event_type in DISPATCH_TYPES))
    receive_accepted_count = float(sum(1 for e in events if e.event_type in RECEIVE_ACCEPTED_TYPES))

    evt_discrepancies = sum(1 for e in events if e.event_type in DISCREPANCY_EVENT_TYPES)
    sp_discrepancies = sum(1 for sp in sp_records if sp.disposition_status in {"missing", "damaged", "rejected"})
    discrepancy_event_count = float(max(evt_discrepancies, sp_discrepancies))
    dispatch_receive_imbalance = float(abs(dispatch_count - receive_accepted_count))

    # Public verification frequency relative to observed lifecycle span
    verify_count = float(pkg.verify_count)
    if len(events) >= 2:
        span_hours = max(
            1.0,
            (events[-1].occurred_at.timestamp() - events[0].occurred_at.timestamp()) / 3600.0,
        )
    else:
        span_hours = 24.0
    verify_burst_rate = float(verify_count / span_hours)

    # Transit hours computed strictly from paired DISPATCHED -> RECEIVING_* events
    transit_durations = _compute_transit_hours(events, built)
    mean_transit_hours = float(np.mean(transit_durations)) if transit_durations else 0.0
    min_transit_hours = float(np.min(transit_durations)) if transit_durations else 0.0
    max_transit_hours = float(np.max(transit_durations)) if transit_durations else 0.0

    is_gov = 1.0 if pkg.allocation_type == "GOVERNMENT" else 0.0
    terminal_anomaly = 1.0 if pkg.status in {"quarantined", "rejected", "missing"} else 0.0

    # --- Graph features ---
    org_sequence, edge_pairs, shipment_refs = _trace_org_path(pkg, events, built)
    involved_orgs = list(dict.fromkeys(org_sequence + [pkg.custodian_org_ref]))
    if pkg.current_shipment_ref and pkg.current_shipment_ref not in shipment_refs:
        shipment_refs.append(pkg.current_shipment_ref)
    for sp in sp_records:
        if sp.shipment_ref not in shipment_refs:
            shipment_refs.append(sp.shipment_ref)

    custodian_bw = float(built.org_betweenness.get(pkg.custodian_org_ref, 0.0))
    path_bws = [float(built.org_betweenness.get(o, 0.0)) for o in involved_orgs]
    max_path_bw = float(max(path_bws)) if path_bws else 0.0
    org_path_length = float(len(set(involved_orgs)))

    unexpected_tier_count = 0
    has_cycle_or_reverse = 0.0
    visited_orgs: set[str] = set()
    for u, v, evt_type in edge_pairs:
        u_org = built.orgs_by_ref.get(u)
        v_org = built.orgs_by_ref.get(v)
        if is_unexpected_tier_transition(u_org, v_org, pkg.allocation_type, evt_type, alloc):
            unexpected_tier_count += 1
        if v in visited_orgs and evt_type != "REJECTED_HANDOVER":
            has_cycle_or_reverse = 1.0
        visited_orgs.add(u)
        visited_orgs.add(v)
    if unexpected_tier_count > 0:
        has_cycle_or_reverse = 1.0

    # Broken custody chain check: wholesaler or pharmacy holding custody without upstream dispatch/receive
    cust_org = built.orgs_by_ref.get(pkg.custodian_org_ref)
    missing_upstream = 0.0
    if cust_org and cust_org.organization_type in {"wholesaler", "pharmacy"}:
        if dispatch_count == 0 and receive_accepted_count == 0:
            missing_upstream = 1.0

    # Government diversion graph check
    gov_mismatch = 0.0
    if is_gov == 1.0:
        for o_ref in involved_orgs:
            org = built.orgs_by_ref.get(o_ref)
            if org is None:
                continue
            if org.organization_type == "pharmacy" and org.pharmacy_classification != "GOVERNMENT":
                gov_mismatch = 1.0
                break
            if alloc and org.organization_type == "pharmacy" and o_ref != alloc.intended_pharmacy_org_ref:
                gov_mismatch = 1.0
                break

    # Leave-one-out structural edge discrepancy rate on traversed (u, v) edges
    edge_rates: list[float] = []
    for u, v, _ in edge_pairs:
        if built.org_graph.has_edge(u, v):
            edata = built.org_graph[u][v]
            total_pkgs = len(edata["package_refs"] - {pkg.package_ref})
            disc_pkgs = len(edata["discrepant_package_refs"] - {pkg.package_ref})
            if total_pkgs > 0:
                edge_rates.append(disc_pkgs / total_pkgs)
    path_edge_discrepancy_rate = float(np.mean(edge_rates)) if edge_rates else 0.0

    # Leave-one-out ego-network neighbor anomaly signal across shared shipments & orgs
    neighbor_pkgs: set[str] = set()
    for s_ref in shipment_refs:
        neighbor_pkgs.update(built.packages_by_shipment.get(s_ref, set()))
    for o_ref in involved_orgs:
        org = built.orgs_by_ref.get(o_ref)
        # Focus ego contamination on intermediary/retail nodes rather than huge manufacturer hubs
        if org is None or org.organization_type != "manufacturer":
            neighbor_pkgs.update(built.packages_by_org.get(o_ref, set()))
    neighbor_pkgs.discard(pkg.package_ref)

    if neighbor_pkgs:
        flagged_neighbors = 0
        for np_ref in neighbor_pkgs:
            np_pkg = built.packages_by_ref.get(np_ref)
            if np_pkg is None:
                continue
            np_evts = built.events_by_package.get(np_ref, [])
            np_has_disc = any(e.event_type in DISCREPANCY_EVENT_TYPES for e in np_evts)
            if (
                np_pkg.status in {"quarantined", "rejected", "missing"}
                or np_pkg.verify_count >= 5
                or np_has_disc
            ):
                flagged_neighbors += 1
        ego_neighbor_anomaly_signal = float(flagged_neighbors / len(neighbor_pkgs))
    else:
        ego_neighbor_anomaly_signal = 0.0

    cycle_scores = [float(built.org_cycle_counts.get(o, 0)) for o in involved_orgs]
    org_reciprocity_cycle_score = float(max(cycle_scores)) if cycle_scores else 0.0

    degree_ratios: list[float] = []
    for o_ref in involved_orgs:
        org = built.orgs_by_ref.get(o_ref)
        if org and org.organization_type in {"distributor", "wholesaler"} and o_ref in built.org_graph:
            in_d = max(1, built.org_graph.in_degree(o_ref))
            out_d = built.org_graph.out_degree(o_ref)
            degree_ratios.append(out_d / in_d)
    org_out_in_degree_ratio = float(max(degree_ratios)) if degree_ratios else 0.0

    feature_row = {
        "verify_count": verify_count,
        "verify_burst_rate": verify_burst_rate,
        "event_count": event_count,
        "dispatch_count": dispatch_count,
        "receive_accepted_count": receive_accepted_count,
        "discrepancy_event_count": discrepancy_event_count,
        "dispatch_receive_imbalance": dispatch_receive_imbalance,
        "is_government_allocation": is_gov,
        "mean_transit_hours": mean_transit_hours,
        "min_transit_hours": min_transit_hours,
        "max_transit_hours": max_transit_hours,
        "terminal_anomaly_status": terminal_anomaly,
        "custodian_betweenness_centrality": custodian_bw,
        "max_path_betweenness_centrality": max_path_bw,
        "org_path_length": org_path_length,
        "unexpected_tier_transitions": float(unexpected_tier_count),
        "has_cycle_or_reverse_flow": has_cycle_or_reverse,
        "missing_upstream_custody_chain": missing_upstream,
        "gov_commercial_graph_mismatch": gov_mismatch,
        "path_edge_discrepancy_rate": path_edge_discrepancy_rate,
        "ego_neighbor_anomaly_signal": ego_neighbor_anomaly_signal,
        "org_reciprocity_cycle_score": org_reciprocity_cycle_score,
        "org_out_in_degree_ratio": org_out_in_degree_ratio,
    }

    anomaly_hints = {
        "gov_mismatch": bool(gov_mismatch > 0),
        "missing_upstream": bool(missing_upstream > 0),
        "unexpected_tier_transitions": unexpected_tier_count,
        "has_cycle_or_reverse": bool(has_cycle_or_reverse > 0),
        "discrepancy_event_count": discrepancy_event_count,
        "verify_count": verify_count,
        "min_transit_hours": min_transit_hours,
        "max_transit_hours": max_transit_hours,
        "ego_neighbor_anomaly_signal": ego_neighbor_anomaly_signal,
        "path_edge_discrepancy_rate": path_edge_discrepancy_rate,
        "org_reciprocity_cycle_score": org_reciprocity_cycle_score,
    }

    return ExtractedPackageContext(
        package_ref=pkg.package_ref,
        feature_row=feature_row,
        involved_orgs=involved_orgs,
        involved_shipments=shipment_refs,
        involved_events=[e.event_ref for e in events],
        anomaly_hints=anomaly_hints,
    )


def _compute_transit_hours(
    events: list[TraceabilityEventInput],
    built: BuiltSupplyChainGraph,
) -> list[float]:
    durations: list[float] = []
    dispatch_times: dict[str, float] = {}
    for evt in events:
        if evt.event_type in DISPATCH_TYPES and evt.shipment_ref:
            dispatch_times[evt.shipment_ref] = evt.occurred_at.timestamp()
        elif (
            evt.event_type in (RECEIVE_ACCEPTED_TYPES | DISCREPANCY_EVENT_TYPES)
            and evt.shipment_ref
            and evt.shipment_ref in dispatch_times
        ):
            delta_h = (evt.occurred_at.timestamp() - dispatch_times[evt.shipment_ref]) / 3600.0
            durations.append(max(0.0, delta_h))

    if not durations:
        for sp in built.shipment_pkgs_by_package.get(events[0].package_ref if events else "", []):
            ship = built.shipments_by_ref.get(sp.shipment_ref)
            if ship and ship.dispatched_at and ship.received_at:
                delta_h = (ship.received_at.timestamp() - ship.dispatched_at.timestamp()) / 3600.0
                durations.append(max(0.0, delta_h))
    return durations


def _trace_org_path(
    pkg: PackageInput,
    events: list[TraceabilityEventInput],
    built: BuiltSupplyChainGraph,
) -> tuple[list[str], list[tuple[str, str, str]], list[str]]:
    orgs: list[str] = []
    edges: list[tuple[str, str, str]] = []
    shipments: list[str] = []

    if pkg.manufacturer_org_ref:
        orgs.append(pkg.manufacturer_org_ref)

    for evt in events:
        if evt.shipment_ref and evt.shipment_ref not in shipments:
            shipments.append(evt.shipment_ref)

        if evt.event_type in DISPATCH_TYPES and evt.target_org_ref:
            u, v = evt.actor_org_ref, evt.target_org_ref
            orgs.extend([u, v])
            edges.append((u, v, evt.event_type))
        elif evt.event_type in (RECEIVE_ACCEPTED_TYPES | DISCREPANCY_EVENT_TYPES) and evt.target_org_ref:
            if evt.event_type == "REJECTED_HANDOVER":
                u, v = evt.actor_org_ref, evt.target_org_ref
            else:
                u, v = evt.target_org_ref, evt.actor_org_ref
            orgs.extend([u, v])
            edges.append((u, v, evt.event_type))
        else:
            orgs.append(evt.actor_org_ref)

    # Also inspect shipments linked via shipment_packages when events are incomplete
    for sp in built.shipment_pkgs_by_package.get(pkg.package_ref, []):
        ship = built.shipments_by_ref.get(sp.shipment_ref)
        if ship:
            orgs.extend([ship.from_org_ref, ship.to_org_ref])
            pair = (ship.from_org_ref, ship.to_org_ref, "SHIPMENT_LINK")
            if (ship.from_org_ref, ship.to_org_ref, "DISPATCHED") not in edges:
                edges.append(pair)

    return orgs, edges, shipments
