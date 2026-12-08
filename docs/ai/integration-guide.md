# PharmaTrace AI — FastAPI Integration Guide (Express ↔ FastAPI)

## 1. Architecture & Boundary Contract

```text
React Investigator Portal
        │  (JWT HttpOnly cookie, existing M9 auth)
        ▼
Express Backend (server/src/services/investigator.service.js + ai.service.js)
        │  1. Reads MariaDB (organizations, batches, allocations, packages, shipments, events)
        │  2. Builds Contract v1.0 JSON snapshot (no PII, no DB secrets)
        │  3. Sends HTTPS/HTTP POST /v1/analyze with Authorization: Bearer <AI_SERVICE_TOKEN>
        ▼
Python FastAPI Service (ai-service/, default http://127.0.0.1:8000)
        │  4. Validates Bearer token & schema
        │  5. Builds NetworkX supply-chain graph + extracts 23 features
        │  6. Scores packages & returns explainable predictions + stable fingerprints
        ▼
Express Backend
        │  7. Validates response schema & deduplicates via fingerprint
        │  8. Inserts approved alerts into MariaDB investigation_alerts
        ▼
Investigator Alerts UI (Human regulatory review)
```

**Security & Ownership Rules:**
- FastAPI **never** connects to MariaDB and **never** receives database credentials.
- React **never** calls FastAPI directly and **never** embeds `AI_SERVICE_TOKEN`.
- AI outputs never mutate `packages.status`, `shipments.status`, or user/organization status automatically.
- If FastAPI is offline or times out, Express logs the failure and continues serving existing deterministic alerts (`POST /api/v1/investigator/alerts/scan`) without interruption.

## 2. Environment Configuration

### FastAPI (`ai-service/.env`)
```env
AI_SERVICE_HOST=127.0.0.1
AI_SERVICE_PORT=8000
AI_SERVICE_TOKEN=replace_with_shared_secret
MODEL_ARTIFACT_PATH=artifacts/model_v1
CONTRACT_VERSION=1.0
ANOMALY_SCORE_THRESHOLD=0.55
MAX_REQUEST_BYTES=5242880
LOG_LEVEL=INFO
```

### Express (`server/.env`)
```env
AI_SERVICE_ENABLED=true
AI_SERVICE_URL=http://127.0.0.1:8000
AI_SERVICE_TOKEN=replace_with_shared_secret
AI_SERVICE_TIMEOUT_MS=15000
```

## 3. Endpoints

FastAPI exposes both the **Handover v1.0 Snapshot Analysis API** and the **Express `ai.service.js` Compatibility API** (matching `origin/ai-module-marwan`):

| Method | Path | Auth Header | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public (internal) | Liveness probe returning `{"status": "ok"}`. |
| `GET` | `/ready` | Public (internal) | Readiness probe returning `200` when `model_v1` is loaded, or `503 MODEL_NOT_READY`. |
| `POST` | `/v1/analyze` | `Authorization: Bearer <token>` or `X-AI-Service-Token` | Full supply-chain snapshot graph analysis returning ranked predictions + fingerprints. |
| `GET` | `/api/v1/health` | Public (internal) | Express `checkAiHealth()` probe returning `{status, service, version, model_loaded}`. |
| `POST` | `/api/v1/score` | `X-AI-Service-Token` or `Authorization: Bearer <token>` | Express `scorePackageWithAi()` single-package risk assessment returning `{risk_score, raw_probability, baseline_risk_score, risk_level, is_anomalous_pattern, signals, feature_summary, decision_support_notice}`. |
| `POST` | `/api/v1/score/batch` | `X-AI-Service-Token` or `Authorization: Bearer <token>` | Express `scoreBatchWithAi()` batch scoring returning `{count, results}`. |

OpenAPI interactive docs are served locally at `http://127.0.0.1:8000/docs` and `/openapi.json`.

## 4. Request Contract Example (`POST /v1/analyze`)

See `ai-service/data/sample/sample_snapshot.json` for a complete 80-package payload. Minimal example:

```json
{
  "contract_version": "1.0",
  "request_id": "req-2026-11-20-001",
  "generated_at": "2026-11-20T14:30:00Z",
  "analysis_window": {
    "start": "2026-11-01T00:00:00Z",
    "end": "2026-11-20T14:30:00Z"
  },
  "snapshot": {
    "organizations": [
      {
        "organization_ref": "ORG-MFG-001",
        "organization_type": "manufacturer",
        "pharmacy_classification": "NOT_APPLICABLE",
        "status": "active"
      },
      {
        "organization_ref": "ORG-PPH-001",
        "organization_type": "pharmacy",
        "pharmacy_classification": "PRIVATE_COMMERCIAL",
        "status": "active"
      }
    ],
    "batches": [
      {
        "batch_ref": "BATCH-001",
        "product_ref": "PROD-001",
        "manufacturer_org_ref": "ORG-MFG-001",
        "release_status": "Released"
      }
    ],
    "government_allocations": [
      {
        "allocation_ref": "ALLOC-001",
        "batch_ref": "BATCH-001",
        "intended_pharmacy_org_ref": "ORG-GPH-001",
        "authorized_route_type": "STANDARD_FOUR_TIER",
        "status": "ACTIVE"
      }
    ],
    "packages": [
      {
        "package_ref": "PT-PKG-001",
        "batch_ref": "BATCH-001",
        "manufacturer_org_ref": "ORG-MFG-001",
        "status": "accepted",
        "custodian_org_ref": "ORG-PPH-001",
        "verify_count": 1,
        "allocation_type": "GOVERNMENT",
        "government_allocation_ref": "ALLOC-001"
      }
    ],
    "shipments": [
      {
        "shipment_ref": "SHIP-001",
        "from_org_ref": "ORG-MFG-001",
        "to_org_ref": "ORG-PPH-001",
        "status": "accepted"
      }
    ],
    "shipment_packages": [
      {
        "shipment_ref": "SHIP-001",
        "package_ref": "PT-PKG-001",
        "disposition_status": "accepted",
        "scanned_at_receiving": true
      }
    ],
    "events": [
      {
        "event_ref": "EVT-001",
        "event_type": "DISPATCHED",
        "package_ref": "PT-PKG-001",
        "shipment_ref": "SHIP-001",
        "actor_org_ref": "ORG-MFG-001",
        "target_org_ref": "ORG-PPH-001",
        "occurred_at": "2026-11-19T12:00:00Z",
        "attributes": {}
      }
    ]
  }
}
```

## 5. Mapping Predictions to MariaDB `investigation_alerts`

Each prediction object returned in `predictions[]` contains:
- `fingerprint`: Stable SHA-256 identifier for Express deduplication.
- `suggested_alert_type`: Pre-mapped to existing M9 `investigation_alerts.alert_type` ENUM values (`GOVERNMENT_DIVERSION_INDICATOR`, `BROKEN_CUSTODY_HISTORY`, `SHADOW_DIVERSION_RISK`, `SHIPMENT_QUANTITY_DISCREPANCY`, `UNUSUAL_VERIFICATION_PATTERN`, `UNAUTHORIZED_CUSTODY_ACTIVITY`).
- `severity`: `LOW | MEDIUM | HIGH | CRITICAL` (matches `investigation_alerts.severity` ENUM).
- `anomaly_score`: `0.000` to `1.000` (fits `DECIMAL(4,3)`).
- `contributing_features` + `evidence` + `model`: Ready to serialize into `feature_attributions` JSON column.

## 6. Error Codes

| HTTP Status | Error Code | Meaning |
| :---: | :--- | :--- |
| `400` | `PAYLOAD_TOO_LARGE` / `HTTP_ERROR` | Request exceeds size limit or is malformed. |
| `401` | `INVALID_OR_MISSING_TOKEN` | Missing or invalid service Bearer token. |
| `409` | `UNSUPPORTED_CONTRACT_VERSION` | `contract_version` does not match `"1.0"`. |
| `422` | `VALIDATION_ERROR` | Pydantic request schema validation error. |
| `500` | `INTERNAL_INFERENCE_ERROR` | Unexpected inference error (stack traces withheld). |
| `503` | `MODEL_NOT_READY` / `SERVICE_AUTH_NOT_CONFIGURED` | Model artifact unavailable or token unset. |
