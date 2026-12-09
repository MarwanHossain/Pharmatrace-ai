"""API contract tests for FastAPI health, readiness, auth, validation, and error handling."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import pytest

from app.core.config import AI_SERVICE_ROOT, get_settings
from app.main import app
from app.models.loader import model_registry


@pytest.fixture(autouse=True)
def configure_test_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AI_SERVICE_TOKEN", "test-internal-bearer-token")
    monkeypatch.setenv("MODEL_ARTIFACT_PATH", str(AI_SERVICE_ROOT / "artifacts" / "model_v1"))
    get_settings.cache_clear()
    model_registry.load(AI_SERVICE_ROOT / "artifacts" / "model_v1")
    yield
    get_settings.cache_clear()


def _minimal_valid_payload(contract_version: str = "1.0", empty_snapshot: bool = False) -> dict:
    now = datetime(2026, 11, 20, 14, 30, tzinfo=timezone.utc)
    if empty_snapshot:
        snapshot = {"organizations": [], "packages": [], "shipments": [], "events": []}
    else:
        snapshot = {
            "organizations": [
                {"organization_ref": "ORG-MFG-1", "organization_type": "manufacturer", "pharmacy_classification": "NOT_APPLICABLE", "status": "active"},
                {"organization_ref": "ORG-DIST-1", "organization_type": "distributor", "pharmacy_classification": "NOT_APPLICABLE", "status": "active"},
                {"organization_ref": "ORG-WHOL-1", "organization_type": "wholesaler", "pharmacy_classification": "NOT_APPLICABLE", "status": "active"},
                {"organization_ref": "ORG-PHM-1", "organization_type": "pharmacy", "pharmacy_classification": "PRIVATE_COMMERCIAL", "status": "active"},
            ],
            "packages": [
                {
                    "package_ref": "PKG-NORM-001",
                    "batch_ref": "BATCH-001",
                    "manufacturer_org_ref": "ORG-MFG-1",
                    "status": "accepted",
                    "custodian_org_ref": "ORG-PHM-1",
                    "verify_count": 1,
                    "allocation_type": "COMMERCIAL",
                }
            ],
            "shipments": [
                {"shipment_ref": "SHP-1", "from_org_ref": "ORG-MFG-1", "to_org_ref": "ORG-DIST-1", "status": "accepted"},
                {"shipment_ref": "SHP-2", "from_org_ref": "ORG-DIST-1", "to_org_ref": "ORG-WHOL-1", "status": "accepted"},
                {"shipment_ref": "SHP-3", "from_org_ref": "ORG-WHOL-1", "to_org_ref": "ORG-PHM-1", "status": "accepted"},
            ],
            "events": [
                {"event_ref": "E1", "event_type": "PACKAGE_SERIALIZED", "package_ref": "PKG-NORM-001", "actor_org_ref": "ORG-MFG-1", "occurred_at": (now - timedelta(hours=60)).isoformat()},
                {"event_ref": "E2", "event_type": "DISPATCHED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-1", "actor_org_ref": "ORG-MFG-1", "target_org_ref": "ORG-DIST-1", "occurred_at": (now - timedelta(hours=55)).isoformat()},
                {"event_ref": "E3", "event_type": "RECEIVING_ACCEPTED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-1", "actor_org_ref": "ORG-DIST-1", "target_org_ref": "ORG-MFG-1", "occurred_at": (now - timedelta(hours=40)).isoformat()},
                {"event_ref": "E4", "event_type": "DISPATCHED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-2", "actor_org_ref": "ORG-DIST-1", "target_org_ref": "ORG-WHOL-1", "occurred_at": (now - timedelta(hours=36)).isoformat()},
                {"event_ref": "E5", "event_type": "RECEIVING_ACCEPTED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-2", "actor_org_ref": "ORG-WHOL-1", "target_org_ref": "ORG-DIST-1", "occurred_at": (now - timedelta(hours=20)).isoformat()},
                {"event_ref": "E6", "event_type": "DISPATCHED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-3", "actor_org_ref": "ORG-WHOL-1", "target_org_ref": "ORG-PHM-1", "occurred_at": (now - timedelta(hours=16)).isoformat()},
                {"event_ref": "E7", "event_type": "RECEIVING_ACCEPTED", "package_ref": "PKG-NORM-001", "shipment_ref": "SHP-3", "actor_org_ref": "ORG-PHM-1", "target_org_ref": "ORG-WHOL-1", "occurred_at": (now - timedelta(hours=4)).isoformat()},
            ],
        }
    return {
        "contract_version": contract_version,
        "request_id": "req-contract-001",
        "generated_at": now.isoformat(),
        "analysis_window": {
            "start": (now - timedelta(days=7)).isoformat(),
            "end": now.isoformat(),
        },
        "snapshot": snapshot,
    }


def test_health_and_ready_endpoints():
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        r = client.get("/ready")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ready"
        assert data["model_loaded"] is True
        assert data["model_version"] == "1.0.0"


def test_ready_returns_503_when_model_unloaded():
    with TestClient(app) as client:
        model_registry.bundle = None
        model_registry.load_error = "Missing artifact"
        r = client.get("/ready")
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "MODEL_NOT_READY"


def test_analyze_requires_valid_bearer_token():
    payload = _minimal_valid_payload()
    with TestClient(app) as client:
        r_missing = client.post("/v1/analyze", json=payload)
        assert r_missing.status_code == 401
        assert r_missing.json()["error"]["code"] == "INVALID_OR_MISSING_TOKEN"

        r_wrong = client.post(
            "/v1/analyze",
            json=payload,
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert r_wrong.status_code == 401
        assert r_wrong.json()["error"]["code"] == "INVALID_OR_MISSING_TOKEN"


def test_analyze_normal_and_empty_snapshots():
    headers = {"Authorization": "Bearer test-internal-bearer-token"}
    with TestClient(app) as client:
        r_empty = client.post(
            "/v1/analyze",
            json=_minimal_valid_payload(empty_snapshot=True),
            headers=headers,
        )
        assert r_empty.status_code == 200
        body = r_empty.json()
        assert body["status"] == "success"
        assert body["predictions"] == []
        assert body["analysis"]["analyzed_entities"] == 0

        r_norm = client.post(
            "/v1/analyze",
            json=_minimal_valid_payload(empty_snapshot=False),
            headers=headers,
        )
        assert r_norm.status_code == 200
        norm_body = r_norm.json()
        assert norm_body["request_id"] == "req-contract-001"
        assert norm_body["predictions"] == []


def test_analyze_rejects_unsupported_contract_version_with_409():
    headers = {"Authorization": "Bearer test-internal-bearer-token"}
    with TestClient(app) as client:
        r = client.post(
            "/v1/analyze",
            json=_minimal_valid_payload(contract_version="9.9"),
            headers=headers,
        )
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "UNSUPPORTED_CONTRACT_VERSION"


def test_analyze_rejects_invalid_schema_with_422():
    headers = {"Authorization": "Bearer test-internal-bearer-token"}
    with TestClient(app) as client:
        r = client.post(
            "/v1/analyze",
            json={"contract_version": "1.0", "request_id": "bad"},
            headers=headers,
        )
        assert r.status_code == 422
        assert r.json()["status"] == "error"
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_analyze_returns_503_when_model_unavailable():
    headers = {"Authorization": "Bearer test-internal-bearer-token"}
    with TestClient(app) as client:
        model_registry.bundle = None
        model_registry.load_error = "Unavailable"
        r = client.post("/v1/analyze", json=_minimal_valid_payload(), headers=headers)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "MODEL_NOT_READY"


def test_compat_express_health_score_and_batch_endpoints():
    headers = {"X-AI-Service-Token": "test-internal-bearer-token"}
    with TestClient(app) as client:
        h = client.get("/api/v1/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["model_loaded"] is True

        r_unauth = client.post("/api/v1/score", json={"serial": "SN-TEST-01"})
        assert r_unauth.status_code == 401

        score_payload = {
            "entity_type": "package",
            "entity_id": "SN-TEST-01",
            "serial": "SN-TEST-01",
            "allocation_type": "GOVERNMENT",
            "status": "in_custody",
            "verify_count": 12,
            "expected_qty": 10,
            "received_qty": 8,
            "days_to_expiry": 180,
            "custodian_org_id": "ORG-PPH-1",
            "events": [
                {
                    "id": "101",
                    "serial": "SN-TEST-01",
                    "event_type": "DISPATCHED",
                    "actor_org_id": "ORG-MFG-1",
                    "target_org_id": "ORG-PPH-1",
                    "shipment_ref": "SHP-99",
                    "created_at": "2026-11-19T10:00:00Z",
                    "event_payload": {},
                }
            ],
            "organizations": [
                {"id": "ORG-MFG-1", "name": "Apex Pharma", "org_type": "manufacturer", "license_active": True},
                {"id": "ORG-PPH-1", "name": "City Care Pharmacy", "org_type": "pharmacy", "pharmacy_classification": "PRIVATE_COMMERCIAL", "license_active": True},
            ],
        }

        s = client.post("/api/v1/score", json=score_payload, headers=headers)
        assert s.status_code == 200
        body = s.json()
        assert body["serial"] == "SN-TEST-01"
        assert 0 <= body["risk_score"] <= 100
        assert 0.0 <= body["raw_probability"] <= 1.0
        assert 0 <= body["baseline_risk_score"] <= 100
        assert body["risk_level"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
        assert body["is_anomalous_pattern"] is True
        assert body["model_version"] == "1.0.0"
        assert len(body["signals"]) > 0

        b = client.post(
            "/api/v1/score/batch",
            json={"items": [score_payload, {"serial": "SN-CLEAN-02", "verify_count": 0}]},
            headers=headers,
        )
        assert b.status_code == 200
        b_body = b.json()
        assert b_body["count"] == 2
        assert len(b_body["results"]) == 2

def test_analyze_rejects_oversized_request_with_413():
    headers = {
        "Authorization": "Bearer test-internal-bearer-token"
    }

    oversized_body = b"x" * (5 * 1024 * 1024 + 1)

    with TestClient(app) as client:
        response = client.post(
            "/v1/analyze",
            content=oversized_body,
            headers=headers,
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
def test_analyze_rejects_oversized_stream_without_content_length():
    headers = {
        "Authorization": "Bearer test-internal-bearer-token"
    }

    chunks = iter([
        b"x" * (2 * 1024 * 1024),
        b"x" * (3 * 1024 * 1024 + 1),
    ])

    with TestClient(app) as client:
        response = client.post(
            "/v1/analyze",
            content=chunks,
            headers=headers,
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert "x-request-id" in response.headers