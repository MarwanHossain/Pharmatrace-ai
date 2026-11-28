"""API endpoint tests for PharmaTrace AI FastAPI microservice."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_health_endpoint_returns_ok() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["model_loaded"] is True


def test_protected_endpoints_reject_missing_or_wrong_token() -> None:
    with TestClient(app) as client:
        r1 = client.get("/api/v1/model-info")
        assert r1.status_code == 401

        r2 = client.post(
            "/api/v1/score",
            headers={"X-AI-Service-Token": "wrong-token"},
            json={"serial": "SN-1"},
        )
        assert r2.status_code == 401


def test_score_and_batch_endpoints_with_valid_token() -> None:
    headers = {"X-AI-Service-Token": settings.AI_SERVICE_TOKEN}
    payload = {
        "entity_type": "alert",
        "entity_id": "ALT-100",
        "serial": "SN-PT-000100",
        "allocation_type": "COMMERCIAL",
        "status": "quarantined",
        "verify_count": 7,
        "expected_qty": 40,
        "received_qty": 25,
        "custodian_org_id": "ORG-PHM-01",
        "events": [
            {
                "event_type": "COMMISSIONED",
                "actor_org_id": "ORG-MFG-01",
                "target_org_id": "ORG-MFG-01",
                "created_at": "2026-09-01T08:00:00+00:00",
            },
            {
                "event_type": "SHIPPED",
                "actor_org_id": "ORG-MFG-01",
                "target_org_id": "ORG-PHM-01",
                "created_at": "2026-09-01T12:00:00+00:00",
            },
        ],
    }

    with TestClient(app) as client:
        info = client.get("/api/v1/model-info", headers=headers)
        assert info.status_code == 200
        assert info.json()["feature_count"] == 26

        single = client.post("/api/v1/score", headers=headers, json=payload)
        assert single.status_code == 200
        s_body = single.json()
        assert 0 <= s_body["risk_score"] <= 100
        assert s_body["risk_score"] >= 60
        assert "decision_support_notice" in s_body

        batch = client.post(
            "/api/v1/score/batch",
            headers=headers,
            json={"items": [payload, {"serial": "SN-LOW", "verify_count": 1}]},
        )
        assert batch.status_code == 200
        b_body = batch.json()
        assert b_body["count"] == 2
        assert len(b_body["results"]) == 2
