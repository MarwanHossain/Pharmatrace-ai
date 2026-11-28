"""Graph-enhanced feature extraction using NetworkX supply-chain topology.

Captures structural/relational anomalies:
- Disconnected custody chains (broken custody history)
- Tier skipping & reverse-tier flows (shadow diversion)
- Cycles in custody transfers
- Government-to-commercial diversion edges
- Unlicensed/unrecognized actor edges
- Rarity of org-to-org transfer edges in the global supply-chain graph
"""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np
import pandas as pd

from app.graph.builder import build_package_custody_subgraph, build_supply_chain_graph

GRAPH_FEATURE_COLUMNS = [
    "custody_hop_count",
    "custody_node_count",
    "disconnected_custody_components",
    "tier_skip_count",
    "reverse_tier_flow",
    "cycle_detected",
    "govt_to_commercial_edge",
    "unlicensed_actor_edge",
    "min_edge_support",
    "mean_edge_rarity",
    "custodian_in_degree",
    "custodian_out_degree",
    "custodian_clustering",
]


def extract_package_graph_features(
    pkg: dict[str, Any],
    pkg_events: list[dict[str, Any]],
    global_graph: nx.DiGraph,
    org_lookup: dict[str, dict[str, Any]],
) -> dict[str, float]:
    """Extract graph-based structural and neighborhood features for one package."""
    sub = build_package_custody_subgraph(pkg_events, org_lookup)
    hop_count = float(sub.number_of_edges())
    node_count = float(sub.number_of_nodes())

    if sub.number_of_nodes() > 0:
        disconnected = float(nx.number_weakly_connected_components(sub))
    else:
        disconnected = 1.0

    # Check if custody edges exist; if a package has >1 node but disconnected components > 1,
    # that indicates a broken custody link.
    tier_skip_count = 0.0
    reverse_tier_flow = 0.0
    govt_to_commercial = 0.0
    unlicensed_actor = 0.0
    edge_weights: list[float] = []

    for u, v in sub.edges():
        u_data = sub.nodes[u]
        v_data = sub.nodes[v]
        u_tier = int(u_data.get("tier", 3))
        v_tier = int(v_data.get("tier", 3))
        u_type = str(u_data.get("org_type", "unknown"))
        v_type = str(v_data.get("org_type", "unknown"))

        if v_tier - u_tier > 1:
            tier_skip_count += 1.0
        if v_tier < u_tier:
            reverse_tier_flow += 1.0
        if u_type == "govt_hospital" and v_type != "govt_hospital":
            govt_to_commercial += 1.0
        if not bool(u_data.get("license_active", True)) or not bool(v_data.get("license_active", True)):
            unlicensed_actor += 1.0

        w = 1.0
        if global_graph.has_edge(u, v):
            w = float(global_graph[u][v].get("weight", 1))
        edge_weights.append(w)

    # Also check node-level unlicensed involvement even if no edge
    for _, ndata in sub.nodes(data=True):
        if not bool(ndata.get("license_active", True)):
            unlicensed_actor = max(unlicensed_actor, 1.0)

    # Check for directed cycle in custody subgraph
    try:
        has_cycle = 1.0 if not nx.is_directed_acyclic_graph(sub) else 0.0
    except Exception:
        has_cycle = 0.0

    min_edge_support = float(min(edge_weights)) if edge_weights else 0.0
    mean_edge_rarity = float(np.mean([1.0 / (1.0 + w) for w in edge_weights])) if edge_weights else 1.0

    custodian_id = str(pkg.get("custodian_org_id") or "")
    if custodian_id and custodian_id in global_graph:
        in_deg = float(global_graph.in_degree(custodian_id))
        out_deg = float(global_graph.out_degree(custodian_id))
        clustering = float(nx.clustering(global_graph.to_undirected(), custodian_id))
    else:
        in_deg = 0.0
        out_deg = 0.0
        clustering = 0.0

    return {
        "custody_hop_count": hop_count,
        "custody_node_count": node_count,
        "disconnected_custody_components": disconnected,
        "tier_skip_count": tier_skip_count,
        "reverse_tier_flow": reverse_tier_flow,
        "cycle_detected": has_cycle,
        "govt_to_commercial_edge": govt_to_commercial,
        "unlicensed_actor_edge": unlicensed_actor,
        "min_edge_support": min_edge_support,
        "mean_edge_rarity": mean_edge_rarity,
        "custodian_in_degree": in_deg,
        "custodian_out_degree": out_deg,
        "custodian_clustering": clustering,
    }


def extract_graph_features_df(
    packages_df: pd.DataFrame,
    events_df: pd.DataFrame,
    organizations: list[dict[str, Any]],
    reference_events_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, nx.DiGraph]:
    """Extract graph features for all packages using a reference supply-chain graph.

    If `reference_events_df` is provided (e.g., training split events only), the global
    graph is built from it to avoid any test-set edge leakage.
    """
    ref_events = (
        reference_events_df.to_dict(orient="records")
        if reference_events_df is not None
        else events_df.to_dict(orient="records")
    )
    global_graph = build_supply_chain_graph(organizations, ref_events)
    org_lookup = {str(o["id"]): o for o in organizations}

    events_by_serial: dict[str, list[dict[str, Any]]] = {}
    for rec in events_df.to_dict(orient="records"):
        events_by_serial.setdefault(str(rec["serial"]), []).append(rec)

    rows: list[dict[str, float]] = []
    for pkg in packages_df.to_dict(orient="records"):
        serial = str(pkg["serial"])
        rows.append(
            extract_package_graph_features(
                pkg,
                events_by_serial.get(serial, []),
                global_graph,
                org_lookup,
            )
        )

    df = pd.DataFrame(rows, columns=GRAPH_FEATURE_COLUMNS)
    df.index = packages_df.index
    return df, global_graph
