"""NetworkX supply-chain graph construction for PharmaTrace AI."""

from __future__ import annotations

from typing import Any

import networkx as nx


DEFAULT_ORG_TIERS = {
    "manufacturer": 1,
    "distributor": 2,
    "wholesaler": 3,
    "pharmacy": 4,
    "govt_hospital": 4,
}


def build_supply_chain_graph(
    organizations: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> nx.DiGraph:
    """Build a directed supply-chain custody & transfer graph across organizations.

    Nodes represent organizations with attributes (`org_type`, `tier`, `license_active`).
    Directed edges represent observed custody/shipment transfers (`weight` = transfer count).
    """
    graph = nx.DiGraph()
    for org in organizations:
        oid = str(org["id"])
        otype = str(org.get("org_type", "unknown")).lower()
        graph.add_node(
            oid,
            org_type=otype,
            tier=int(org.get("tier") or DEFAULT_ORG_TIERS.get(otype, 3)),
            license_active=bool(org.get("license_active", True)),
            region=str(org.get("region", "")),
        )

    for evt in events:
        etype = str(evt.get("event_type", "")).upper()
        if etype != "SHIPPED":
            continue
        src = evt.get("actor_org_id")
        dst = evt.get("target_org_id")
        if not src or not dst or src == dst:
            continue
        src_s, dst_s = str(src), str(dst)
        if src_s not in graph:
            graph.add_node(src_s, org_type="unknown", tier=3, license_active=True, region="")
        if dst_s not in graph:
            graph.add_node(dst_s, org_type="unknown", tier=3, license_active=True, region="")
        if graph.has_edge(src_s, dst_s):
            graph[src_s][dst_s]["weight"] += 1
        else:
            graph.add_edge(src_s, dst_s, weight=1)

    return graph


def build_package_custody_subgraph(
    pkg_events: list[dict[str, Any]],
    org_lookup: dict[str, dict[str, Any]],
) -> nx.DiGraph:
    """Build a directed custody graph for a single package's chronological events."""
    sub = nx.DiGraph()
    ordered = sorted(pkg_events, key=lambda e: str(e.get("created_at") or ""))

    for evt in ordered:
        etype = str(evt.get("event_type", "")).upper()
        src = evt.get("actor_org_id")
        dst = evt.get("target_org_id")
        if src:
            src_s = str(src)
            if src_s not in sub:
                info = org_lookup.get(src_s, {})
                sub.add_node(
                    src_s,
                    org_type=str(info.get("org_type", "unknown")).lower(),
                    tier=int(info.get("tier") or DEFAULT_ORG_TIERS.get(str(info.get("org_type", "")).lower(), 3)),
                    license_active=bool(info.get("license_active", True)),
                )
        if dst:
            dst_s = str(dst)
            if dst_s not in sub:
                info = org_lookup.get(dst_s, {})
                sub.add_node(
                    dst_s,
                    org_type=str(info.get("org_type", "unknown")).lower(),
                    tier=int(info.get("tier") or DEFAULT_ORG_TIERS.get(str(info.get("org_type", "")).lower(), 3)),
                    license_active=bool(info.get("license_active", True)),
                )
        if etype == "SHIPPED" and src and dst and str(src) != str(dst):
            sub.add_edge(str(src), str(dst), event_type=etype)

    return sub
