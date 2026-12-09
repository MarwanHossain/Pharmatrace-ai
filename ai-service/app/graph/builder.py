"""NetworkX supply-chain graph builder from normalized PharmaTrace snapshots."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
import networkx as nx

from app.schemas.request import (
    GovernmentAllocationInput,
    OrganizationInput,
    PackageInput,
    ShipmentInput,
    ShipmentPackageInput,
    SupplyChainSnapshot,
    TraceabilityEventInput,
)


TIER_ORDER: dict[str, int] = {
    "manufacturer": 0,
    "distributor": 1,
    "wholesaler": 2,
    "pharmacy": 3,
}

DISCREPANCY_EVENT_TYPES = {
    "RECEIVING_MISSING",
    "RECEIVING_DAMAGED",
    "RECEIVING_REJECTED",
    "REJECTED_HANDOVER",
}

RECEIVE_ACCEPTED_TYPES = {
    "RECEIVING_ACCEPTED",
    "RECEIVED",
}

DISPATCH_TYPES = {
    "DISPATCHED",
}


def is_unexpected_tier_transition(
    from_org: OrganizationInput | None,
    to_org: OrganizationInput | None,
    allocation_type: str = "COMMERCIAL",
    event_type: str = "DISPATCHED",
    allocation: GovernmentAllocationInput | None = None,
) -> bool:
    """Return True when an inter-org transfer violates expected supply-chain tier rules."""
    if from_org is None or to_org is None:
        return False
    if event_type == "REJECTED_HANDOVER":
        return False

    from_tier = TIER_ORDER.get(from_org.organization_type)
    to_tier = TIER_ORDER.get(to_org.organization_type)
    if from_tier is None or to_tier is None:
        return False

    if from_org.organization_ref == to_org.organization_ref:
        return True
    if to_tier <= from_tier:
        return True
    if to_tier == from_tier + 1:
        return False

    # Direct skips (e.g., Manufacturer -> Pharmacy or Distributor -> Pharmacy) are valid
    # only for authorized Government allocations explicitly permitting that route.
    if allocation_type.upper() == "GOVERNMENT" and to_org.pharmacy_classification == "GOVERNMENT":
        if allocation is None:
            return False
        if (
            allocation.authorized_route_type == "DIRECT_MANUFACTURER_TO_PHARMACY"
            and from_tier == 0
            and to_tier == 3
        ):
            return False
        if (
            allocation.authorized_route_type == "DIRECT_DISTRIBUTOR_TO_PHARMACY"
            and from_tier == 1
            and to_tier == 3
        ):
            return False

    return True


@dataclass
class BuiltSupplyChainGraph:
    """Container holding the heterogeneous knowledge graph and organization interaction DiGraph."""

    knowledge_graph: nx.MultiDiGraph
    org_graph: nx.DiGraph
    orgs_by_ref: dict[str, OrganizationInput] = field(default_factory=dict)
    packages_by_ref: dict[str, PackageInput] = field(default_factory=dict)
    shipments_by_ref: dict[str, ShipmentInput] = field(default_factory=dict)
    allocations_by_batch: dict[str, GovernmentAllocationInput] = field(default_factory=dict)
    allocations_by_ref: dict[str, GovernmentAllocationInput] = field(default_factory=dict)
    events_by_package: dict[str, list[TraceabilityEventInput]] = field(default_factory=dict)
    shipment_pkgs_by_package: dict[str, list[ShipmentPackageInput]] = field(default_factory=dict)
    packages_by_org: dict[str, set[str]] = field(default_factory=dict)
    packages_by_shipment: dict[str, set[str]] = field(default_factory=dict)
    org_betweenness: dict[str, float] = field(default_factory=dict)
    org_cycle_counts: dict[str, int] = field(default_factory=dict)


class SupplyChainGraphBuilder:
    """Builds typed NetworkX supply-chain graphs from a normalized SupplyChainSnapshot."""

    def build(self, snapshot: SupplyChainSnapshot) -> BuiltSupplyChainGraph:
        kg = nx.MultiDiGraph()
        org_graph = nx.DiGraph()

        orgs_by_ref: dict[str, OrganizationInput] = {
            o.organization_ref: o for o in snapshot.organizations
        }
        packages_by_ref: dict[str, PackageInput] = {
            p.package_ref: p for p in snapshot.packages
        }
        shipments_by_ref: dict[str, ShipmentInput] = {
            s.shipment_ref: s for s in snapshot.shipments
        }
        allocations_by_ref: dict[str, GovernmentAllocationInput] = {
            a.allocation_ref: a for a in snapshot.government_allocations
        }
        allocations_by_batch: dict[str, GovernmentAllocationInput] = {
            a.batch_ref: a for a in snapshot.government_allocations
        }

        for org_ref, org in orgs_by_ref.items():
            kg.add_node(
                f"org:{org_ref}",
                node_type="organization",
                organization_ref=org_ref,
                organization_type=org.organization_type,
                pharmacy_classification=org.pharmacy_classification,
                status=org.status,
            )
            org_graph.add_node(
                org_ref,
                organization_type=org.organization_type,
                pharmacy_classification=org.pharmacy_classification,
                status=org.status,
            )

        for batch in snapshot.batches:
            kg.add_node(
                f"batch:{batch.batch_ref}",
                node_type="batch",
                batch_ref=batch.batch_ref,
                release_status=batch.release_status,
            )
            if batch.manufacturer_org_ref and f"org:{batch.manufacturer_org_ref}" in kg:
                kg.add_edge(
                    f"org:{batch.manufacturer_org_ref}",
                    f"batch:{batch.batch_ref}",
                    relation="PRODUCES",
                )

        packages_by_org: dict[str, set[str]] = defaultdict(set)
        packages_by_shipment: dict[str, set[str]] = defaultdict(set)

        for pkg in snapshot.packages:
            pkg_node = f"pkg:{pkg.package_ref}"
            kg.add_node(
                pkg_node,
                node_type="package",
                package_ref=pkg.package_ref,
                status=pkg.status,
                allocation_type=pkg.allocation_type,
                verify_count=pkg.verify_count,
                custodian_org_ref=pkg.custodian_org_ref,
            )
            batch_node = f"batch:{pkg.batch_ref}"
            if batch_node not in kg:
                kg.add_node(batch_node, node_type="batch", batch_ref=pkg.batch_ref)
            kg.add_edge(batch_node, pkg_node, relation="CONTAINS")

            cust_node = f"org:{pkg.custodian_org_ref}"
            if cust_node not in kg:
                kg.add_node(cust_node, node_type="organization", organization_ref=pkg.custodian_org_ref)
            if pkg.custodian_org_ref not in org_graph:
                org_graph.add_node(pkg.custodian_org_ref)
            kg.add_edge(cust_node, pkg_node, relation="CUSTODIES")
            packages_by_org[pkg.custodian_org_ref].add(pkg.package_ref)

            if pkg.current_shipment_ref:
                packages_by_shipment[pkg.current_shipment_ref].add(pkg.package_ref)

            alloc = (
                allocations_by_ref.get(pkg.government_allocation_ref)
                if pkg.government_allocation_ref
                else allocations_by_batch.get(pkg.batch_ref)
            )
            if alloc:
                dest_node = f"org:{alloc.intended_pharmacy_org_ref}"
                if dest_node not in kg:
                    kg.add_node(
                        dest_node,
                        node_type="organization",
                        organization_ref=alloc.intended_pharmacy_org_ref,
                    )
                kg.add_edge(
                    pkg_node,
                    dest_node,
                    relation="ALLOCATES",
                    allocation_ref=alloc.allocation_ref,
                )

        for ship in snapshot.shipments:
            ship_node = f"ship:{ship.shipment_ref}"
            kg.add_node(
                ship_node,
                node_type="shipment",
                shipment_ref=ship.shipment_ref,
                status=ship.status,
            )
            for org_ref in (ship.from_org_ref, ship.to_org_ref):
                if org_ref not in org_graph:
                    org_graph.add_node(org_ref)
                if f"org:{org_ref}" not in kg:
                    kg.add_node(f"org:{org_ref}", node_type="organization", organization_ref=org_ref)

            kg.add_edge(f"org:{ship.from_org_ref}", ship_node, relation="DISPATCHES")
            kg.add_edge(ship_node, f"org:{ship.to_org_ref}", relation="RECEIVES")

            self._ensure_org_edge(org_graph, ship.from_org_ref, ship.to_org_ref)
            edge_data = org_graph[ship.from_org_ref][ship.to_org_ref]
            edge_data["shipment_count"] += 1
            if ship.status == "reconciliation_required":
                edge_data["discrepancy_shipments"] += 1

        shipment_pkgs_by_package: dict[str, list[ShipmentPackageInput]] = defaultdict(list)
        for sp in snapshot.shipment_packages:
            shipment_pkgs_by_package[sp.package_ref].append(sp)
            packages_by_shipment[sp.shipment_ref].add(sp.package_ref)
            ship_node = f"ship:{sp.shipment_ref}"
            pkg_node = f"pkg:{sp.package_ref}"
            if ship_node in kg and pkg_node in kg:
                kg.add_edge(
                    ship_node,
                    pkg_node,
                    relation="INCLUDES",
                    disposition_status=sp.disposition_status,
                )
            ship = shipments_by_ref.get(sp.shipment_ref)
            if ship and org_graph.has_edge(ship.from_org_ref, ship.to_org_ref):
                edge_data = org_graph[ship.from_org_ref][ship.to_org_ref]
                edge_data["package_refs"].add(sp.package_ref)
                if sp.disposition_status in {"missing", "damaged", "rejected"}:
                    edge_data["discrepant_package_refs"].add(sp.package_ref)

        events_by_package: dict[str, list[TraceabilityEventInput]] = defaultdict(list)
        for evt in snapshot.events:
            events_by_package[evt.package_ref].append(evt)

        for pkg_ref, evts in events_by_package.items():
            evts.sort(key=lambda e: _ensure_utc_sortable(e.occurred_at))
            pkg = packages_by_ref.get(pkg_ref)
            pkg_node = f"pkg:{pkg_ref}"
            if pkg_node not in kg:
                kg.add_node(pkg_node, node_type="package", package_ref=pkg_ref)

            for evt in evts:
                actor_org = evt.actor_org_ref
                target_org = evt.target_org_ref
                if actor_org not in org_graph:
                    org_graph.add_node(actor_org)
                packages_by_org[actor_org].add(pkg_ref)
                if target_org:
                    if target_org not in org_graph:
                        org_graph.add_node(target_org)
                    packages_by_org[target_org].add(pkg_ref)

                if evt.shipment_ref:
                    packages_by_shipment[evt.shipment_ref].add(pkg_ref)
                    ship_node = f"ship:{evt.shipment_ref}"
                    if ship_node in kg:
                        kg.add_edge(ship_node, pkg_node, relation="INCLUDES", event_ref=evt.event_ref)

                # Determine directed transfer direction for org_graph.
                # In shipment.service.js, DISPATCHED has actor=from_org, target=to_org,
                # while RECEIVING_* has actor=to_org, target=from_org.
                if evt.event_type in DISPATCH_TYPES and target_org:
                    u, v = actor_org, target_org
                    self._ensure_org_edge(org_graph, u, v)
                    edge_data = org_graph[u][v]
                    edge_data["event_count"] += 1
                    edge_data["package_refs"].add(pkg_ref)
                    kg.add_edge(
                        f"org:{u}",
                        f"org:{v}",
                        relation="TRANSFERS_TO",
                        package_ref=pkg_ref,
                        shipment_ref=evt.shipment_ref,
                        event_type=evt.event_type,
                    )
                elif evt.event_type in RECEIVE_ACCEPTED_TYPES and target_org:
                    u, v = target_org, actor_org
                    self._ensure_org_edge(org_graph, u, v)
                    edge_data = org_graph[u][v]
                    edge_data["event_count"] += 1
                    edge_data["package_refs"].add(pkg_ref)
                elif evt.event_type in DISCREPANCY_EVENT_TYPES and target_org:
                    u, v = (
                        (actor_org, target_org)
                        if evt.event_type == "REJECTED_HANDOVER"
                        else (target_org, actor_org)
                    )
                    self._ensure_org_edge(org_graph, u, v)
                    edge_data = org_graph[u][v]
                    edge_data["event_count"] += 1
                    edge_data["package_refs"].add(pkg_ref)
                    edge_data["discrepant_package_refs"].add(pkg_ref)

                if pkg and (pkg.status in {"quarantined", "rejected", "missing"} or pkg.verify_count >= 5):
                    if target_org:
                        u, v = (
                            (actor_org, target_org)
                            if evt.event_type in DISPATCH_TYPES
                            else (target_org, actor_org)
                        )
                        if org_graph.has_edge(u, v):
                            org_graph[u][v]["flagged_package_refs"].add(pkg_ref)

        org_betweenness = (
            nx.betweenness_centrality(org_graph, normalized=True)
            if org_graph.number_of_nodes() > 2
            else {n: 0.0 for n in org_graph.nodes()}
        )

        # Count 2-cycles (u -> v and v -> u) per organization node
        org_cycle_counts: dict[str, int] = defaultdict(int)
        for u, v in org_graph.edges():
            if u != v and org_graph.has_edge(v, u):
                org_cycle_counts[u] += 1
                org_cycle_counts[v] += 1

        return BuiltSupplyChainGraph(
            knowledge_graph=kg,
            org_graph=org_graph,
            orgs_by_ref=orgs_by_ref,
            packages_by_ref=packages_by_ref,
            shipments_by_ref=shipments_by_ref,
            allocations_by_batch=allocations_by_batch,
            allocations_by_ref=allocations_by_ref,
            events_by_package=events_by_package,
            shipment_pkgs_by_package=shipment_pkgs_by_package,
            packages_by_org=packages_by_org,
            packages_by_shipment=packages_by_shipment,
            org_betweenness=org_betweenness,
            org_cycle_counts=org_cycle_counts,
        )

    @staticmethod
    def _ensure_org_edge(org_graph: nx.DiGraph, u: str, v: str) -> None:
        if not org_graph.has_edge(u, v):
            org_graph.add_edge(
                u,
                v,
                shipment_count=0,
                discrepancy_shipments=0,
                event_count=0,
                package_refs=set(),
                discrepant_package_refs=set(),
                flagged_package_refs=set(),
            )


def _ensure_utc_sortable(dt: datetime) -> float:
    return dt.timestamp()
