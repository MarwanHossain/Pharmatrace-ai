"""Unit tests for NetworkX supply-chain graph construction and feature extraction."""

from datetime import datetime, timedelta, timezone

from app.graph.builder import SupplyChainGraphBuilder
from app.graph.features import GRAPH_ENHANCED_FEATURE_NAMES, extract_features_from_graph
from app.schemas.request import (
    GovernmentAllocationInput,
    OrganizationInput,
    PackageInput,
    ShipmentInput,
    SupplyChainSnapshot,
    TraceabilityEventInput,
)


def _dt(hours_offset: int) -> datetime:
    return datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(hours=hours_offset)


def test_graph_builder_nodes_edges_and_temporal_ordering():
    snapshot = SupplyChainSnapshot(
        organizations=[
            OrganizationInput(organization_ref="MFG-1", organization_type="manufacturer"),
            OrganizationInput(organization_ref="DIST-1", organization_type="distributor"),
            OrganizationInput(organization_ref="PHARM-1", organization_type="pharmacy", pharmacy_classification="PRIVATE_COMMERCIAL"),
        ],
        packages=[
            PackageInput(
                package_ref="PKG-1",
                batch_ref="B-1",
                manufacturer_org_ref="MFG-1",
                status="accepted",
                custodian_org_ref="PHARM-1",
                verify_count=1,
                allocation_type="COMMERCIAL",
            )
        ],
        shipments=[
            ShipmentInput(shipment_ref="SHP-1", from_org_ref="MFG-1", to_org_ref="DIST-1", status="accepted"),
        ],
        events=[
            TraceabilityEventInput(
                event_ref="E-2",
                event_type="RECEIVING_ACCEPTED",
                package_ref="PKG-1",
                shipment_ref="SHP-1",
                actor_org_ref="DIST-1",
                target_org_ref="MFG-1",
                occurred_at=_dt(10),
            ),
            TraceabilityEventInput(
                event_ref="E-1",
                event_type="DISPATCHED",
                package_ref="PKG-1",
                shipment_ref="SHP-1",
                actor_org_ref="MFG-1",
                target_org_ref="DIST-1",
                occurred_at=_dt(2),
            ),
        ],
    )

    built = SupplyChainGraphBuilder().build(snapshot)
    assert "org:MFG-1" in built.knowledge_graph
    assert "pkg:PKG-1" in built.knowledge_graph
    assert "ship:SHP-1" in built.knowledge_graph
    assert built.org_graph.has_edge("MFG-1", "DIST-1")

    # Events should be sorted chronologically (E-1 before E-2)
    ordered_refs = [e.event_ref for e in built.events_by_package["PKG-1"]]
    assert ordered_refs == ["E-1", "E-2"]

    df, contexts = extract_features_from_graph(built)
    assert list(df.columns) == GRAPH_ENHANCED_FEATURE_NAMES
    assert len(contexts) == 1
    assert contexts[0].feature_row["mean_transit_hours"] == 8.0


def test_graph_features_flag_government_diversion_and_missing_events():
    snapshot = SupplyChainSnapshot(
        organizations=[
            OrganizationInput(organization_ref="MFG-1", organization_type="manufacturer"),
            OrganizationInput(organization_ref="GPH-1", organization_type="pharmacy", pharmacy_classification="GOVERNMENT"),
            OrganizationInput(organization_ref="PPH-1", organization_type="pharmacy", pharmacy_classification="PRIVATE_COMMERCIAL"),
        ],
        government_allocations=[
            GovernmentAllocationInput(
                allocation_ref="ALLOC-1",
                batch_ref="B-GOV",
                intended_pharmacy_org_ref="GPH-1",
                authorized_route_type="DIRECT_MANUFACTURER_TO_PHARMACY",
            )
        ],
        packages=[
            PackageInput(
                package_ref="PKG-DIV",
                batch_ref="B-GOV",
                manufacturer_org_ref="MFG-1",
                status="accepted",
                custodian_org_ref="PPH-1",
                allocation_type="GOVERNMENT",
                government_allocation_ref="ALLOC-1",
            )
        ],
        shipments=[],
        events=[],  # Missing upstream dispatch/receive events
    )

    built = SupplyChainGraphBuilder().build(snapshot)
    df, contexts = extract_features_from_graph(built)
    assert len(df) == 1
    row = contexts[0].feature_row
    assert row["gov_commercial_graph_mismatch"] == 1.0
    assert row["missing_upstream_custody_chain"] == 1.0


def test_duplicate_events_do_not_crash_graph_builder():
    evt = TraceabilityEventInput(
        event_ref="E-DUP",
        event_type="DISPATCHED",
        package_ref="PKG-X",
        shipment_ref="SHP-X",
        actor_org_ref="MFG-1",
        target_org_ref="DIST-1",
        occurred_at=_dt(1),
    )
    snapshot = SupplyChainSnapshot(
        organizations=[
            OrganizationInput(organization_ref="MFG-1", organization_type="manufacturer"),
            OrganizationInput(organization_ref="DIST-1", organization_type="distributor"),
        ],
        packages=[
            PackageInput(
                package_ref="PKG-X",
                batch_ref="B-X",
                status="in_transit",
                custodian_org_ref="DIST-1",
            )
        ],
        shipments=[ShipmentInput(shipment_ref="SHP-X", from_org_ref="MFG-1", to_org_ref="DIST-1")],
        events=[evt, evt],
    )
    built = SupplyChainGraphBuilder().build(snapshot)
    df, contexts = extract_features_from_graph(built)
    assert len(df) == 1
    assert contexts[0].feature_row["dispatch_count"] == 2.0
