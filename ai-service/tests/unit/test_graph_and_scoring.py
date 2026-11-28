"""Unit tests for NetworkX graph construction, graph features, and scoring."""

from __future__ import annotations

from app.graph.builder import build_package_custody_subgraph, build_supply_chain_graph
from app.models.loader import registry
from app.schemas.scoring import PackageScoreRequest, TraceEventInput
from app.services.scoring import score_package
from training.preprocessing.graph_features import extract_package_graph_features


def test_graph_features_detect_tier_skip_and_govt_diversion() -> None:
    orgs = [
        {"id": "ORG-MFG-01", "org_type": "manufacturer", "tier": 1, "license_active": True},
        {"id": "ORG-GOV-01", "org_type": "govt_hospital", "tier": 4, "license_active": True},
        {"id": "ORG-PHM-01", "org_type": "pharmacy", "tier": 4, "license_active": True},
    ]
    events = [
        {"serial": "SN-1", "event_type": "SHIPPED", "actor_org_id": "ORG-MFG-01", "target_org_id": "ORG-GOV-01", "created_at": "2026-09-01T08:00:00Z"},
        {"serial": "SN-1", "event_type": "SHIPPED", "actor_org_id": "ORG-GOV-01", "target_org_id": "ORG-PHM-01", "created_at": "2026-09-01T14:00:00Z"},
    ]
    global_g = build_supply_chain_graph(orgs, events)
    sub = build_package_custody_subgraph(events, {o["id"]: o for o in orgs})
    assert sub.number_of_edges() == 2

    feats = extract_package_graph_features(
        {"serial": "SN-1", "custodian_org_id": "ORG-PHM-01"},
        events,
        global_g,
        {o["id"]: o for o in orgs},
    )
    assert feats["tier_skip_count"] >= 1.0
    assert feats["govt_to_commercial_edge"] >= 1.0


def test_scoring_service_distinguishes_normal_vs_anomalous() -> None:
    registry.load()
    assert registry.is_ready

    normal_req = PackageScoreRequest(
        serial="SN-NORM-001",
        allocation_type="COMMERCIAL",
        status="verified",
        verify_count=1,
        expected_qty=50,
        received_qty=50,
        custodian_org_id="ORG-PHM-01",
        events=[
            TraceEventInput(event_type="COMMISSIONED", actor_org_id="ORG-MFG-01", target_org_id="ORG-MFG-01", created_at="2026-09-01T08:00:00+00:00"),
            TraceEventInput(event_type="SHIPPED", actor_org_id="ORG-MFG-01", target_org_id="ORG-DST-01", created_at="2026-09-01T12:00:00+00:00"),
            TraceEventInput(event_type="RECEIVED", actor_org_id="ORG-DST-01", target_org_id="ORG-DST-01", created_at="2026-09-02T02:00:00+00:00"),
            TraceEventInput(event_type="SHIPPED", actor_org_id="ORG-DST-01", target_org_id="ORG-WHL-01", created_at="2026-09-02T10:00:00+00:00"),
            TraceEventInput(event_type="RECEIVED", actor_org_id="ORG-WHL-01", target_org_id="ORG-WHL-01", created_at="2026-09-03T02:00:00+00:00"),
            TraceEventInput(event_type="SHIPPED", actor_org_id="ORG-WHL-01", target_org_id="ORG-PHM-01", created_at="2026-09-03T10:00:00+00:00"),
            TraceEventInput(event_type="RECEIVED", actor_org_id="ORG-PHM-01", target_org_id="ORG-PHM-01", created_at="2026-09-03T22:00:00+00:00"),
            TraceEventInput(event_type="PUBLIC_VERIFIED", actor_org_id="ORG-PHM-01", created_at="2026-09-04T12:00:00+00:00"),
        ],
    )
    anomalous_req = PackageScoreRequest(
        serial="SN-ANOM-001",
        allocation_type="GOVERNMENT",
        status="quarantined",
        verify_count=9,
        expected_qty=50,
        received_qty=30,
        custodian_org_id="ORG-PHM-01",
        events=[
            TraceEventInput(event_type="COMMISSIONED", actor_org_id="ORG-MFG-01", target_org_id="ORG-MFG-01", created_at="2026-09-01T08:00:00+00:00"),
            TraceEventInput(event_type="SHIPPED", actor_org_id="ORG-MFG-01", target_org_id="ORG-GOV-01", created_at="2026-09-01T12:00:00+00:00"),
            TraceEventInput(event_type="SHIPPED", actor_org_id="ORG-GOV-01", target_org_id="ORG-PHM-01", created_at="2026-09-02T04:00:00+00:00"),
        ],
    )

    normal_res = score_package(normal_req)
    anom_res = score_package(anomalous_req)

    assert normal_res.risk_score < 50
    assert anom_res.risk_score >= 70
    assert anom_res.is_anomalous_pattern is True
    assert len(anom_res.signals) >= 2
