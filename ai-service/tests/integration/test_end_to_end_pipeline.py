"""End-to-end integration tests verifying realistic snapshot inference and grounded evidence."""

import json
from fastapi.testclient import TestClient
import pytest

from app.core.config import AI_SERVICE_ROOT, get_settings
from app.main import app
from app.models.loader import model_registry


@pytest.fixture(autouse=True)
def setup_integration_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AI_SERVICE_TOKEN", "integration-test-secret")
    monkeypatch.setenv("MODEL_ARTIFACT_PATH", str(AI_SERVICE_ROOT / "artifacts" / "model_v1"))
    get_settings.cache_clear()
    model_registry.load(AI_SERVICE_ROOT / "artifacts" / "model_v1")
    yield
    get_settings.cache_clear()


def test_end_to_end_sample_snapshot_and_grounded_evidence():
    sample_path = AI_SERVICE_ROOT / "data" / "sample" / "sample_snapshot.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))

    valid_pkgs = {p["package_ref"] for p in payload["snapshot"]["packages"]}
    valid_orgs = {o["organization_ref"] for o in payload["snapshot"]["organizations"]}
    valid_ships = {s["shipment_ref"] for s in payload["snapshot"]["shipments"]}
    valid_events = {e["event_ref"] for e in payload["snapshot"]["events"]}

    headers = {"Authorization": "Bearer integration-test-secret"}
    with TestClient(app) as client:
        res1 = client.post("/v1/analyze", json=payload, headers=headers)
        res2 = client.post("/v1/analyze", json=payload, headers=headers)

    assert res1.status_code == 200
    assert res2.status_code == 200

    body1 = res1.json()
    body2 = res2.json()

    assert body1["status"] == "success"
    assert body1["analysis"]["analyzed_entities"] == len(valid_pkgs)
    assert body1["analysis"]["anomalies_found"] == len(body1["predictions"])
    assert len(body1["predictions"]) > 0

    # Fingerprints must be deterministic across repeated scans for Express deduplication
    assert [p["fingerprint"] for p in body1["predictions"]] == [
        p["fingerprint"] for p in body2["predictions"]
    ]

    for pred in body1["predictions"]:
        assert 0.0 <= pred["anomaly_score"] <= 1.0
        assert pred["severity"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
        ev = pred["evidence"]
        assert set(ev["package_refs"]).issubset(valid_pkgs)
        assert set(ev["organization_refs"]).issubset(valid_orgs)
        assert set(ev["shipment_refs"]).issubset(valid_ships)
        assert set(ev["event_refs"]).issubset(valid_events)
