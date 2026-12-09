# PharmaTrace AI — Complete AI/ML & FastAPI Module Documentation

**Project:** PharmaTrace AI — Pharmaceutical Supply-Chain Anomaly Detection & Verification System  
**Course:** SE 331: Software Engineering Design Capstone Project (Daffodil International University)  
**Module Owner:** Shakil Shad Noyan (Student ID: `232-35-546`) — Machine Learning & Data Science Engineer  
**Repository:** `https://github.com/MarwanHossain/Pharmatrace-ai`  
**Local Repository Path:**  
**Git Branch:** **Git Branch:** `ai-module` (AI-service development and delivery branch)
**Python Runtime:** `Python 3.12.1` (virtual environment in `ai-service/.venv`)

---

## 1. Executive Summary & Architectural Boundaries

This module delivers an independently runnable **Python FastAPI** AI inference microservice (`ai-service/`) and full research/integration documentation (`docs/ai/`) that adds **graph-enhanced machine learning anomaly detection** on top of PharmaTrace AI's deterministic M9 Express/MariaDB platform.

```mermaid
flowchart LR
    R["React Investigator Portal"] -->|"JWT HttpOnly Cookie"| E["Node.js / Express Backend"]
    E -->|"SQL Queries (Authoritative DB)"| M[("MariaDB 10.11.16")]
    E -->|"POST /v1/analyze or /api/v1/score\n(Bearer / X-AI-Service-Token)"| F["FastAPI AI Service (Port 8000)"]
    F -->|"1. Build NetworkX Graphs\n2. Extract 23 Features\n3. Hybrid Graph-Enhanced Scoring"| P["Predictions + Grounded Evidence + Fingerprints"]
    P --> E
    E -->|"Validate & Persist Advisory Records"| M
```

> **Strict Isolation Guarantees:**
> - Zero files in `client/` or `server/` were modified (`git diff` outside `ai-service/` and `docs/ai/` is empty).
> - FastAPI **never** connects to MariaDB, **never** receives DB credentials, and **never** automatically alters `packages.status`, `shipments.status`, custody, or user accounts.
> - All predictions are **advisory investigation-support signals** reviewed by authorized Investigation Officers.

---

## 2. Folder Structure & File Inventory

### `ai-service/` (Application, Training, Artifacts, Tests)
- **Configuration & Packaging:**
  - `pyproject.toml` — `pytest` root & `pythonpath` config
  - `requirements.txt` — pinned tested Python package versions (FastAPI `0.165.0`, Uvicorn `0.55.0`, Pydantic `2.14.4`, NetworkX `3.7`, scikit-learn `1.9.1`, pandas `3.1.2`, numpy `2.5.5`, Faker `40.63.0`, pytest `9.2.0`, etc.)
  - `.env.example` — safe configuration placeholders (`AI_SERVICE_HOST`, `AI_SERVICE_PORT`, `AI_SERVICE_TOKEN`, `MODEL_ARTIFACT_PATH`, `CONTRACT_VERSION`, `ANOMALY_SCORE_THRESHOLD`, `MAX_REQUEST_BYTES`, `LOG_LEVEL`)
  - `ai-service/README.md` — setup, startup, and reproduction guide
- **FastAPI Core & Endpoints (`app/`):**
  - `app/main.py` — FastAPI app factory, `lifespan` startup model loader, request ID & payload-size middleware, structured `HTTPException` & `RequestValidationError` handlers
  - `app/core/config.py` — `Settings` (`pydantic-settings`)
  - `app/core/security.py` — constant-time `hmac.compare_digest` service authentication accepting both `Authorization: Bearer <token>` and `X-AI-Service-Token: <token>`
  - `app/core/logging.py` — structured stdout logger
  - `app/api/v1/health.py` — `GET /health` and `GET /ready` (`503 MODEL_NOT_READY` when unloaded)
  - `app/api/v1/inference.py` — `POST /v1/analyze` (Handover v1.0 contract)
  - `app/api/v1/compat_score.py` — `GET /api/v1/health`, `POST /api/v1/score`, `POST /api/v1/score/batch` (compatible with Marwan's Express `server/src/services/ai.service.js` on `origin/ai-module-marwan`)
  - `app/schemas/request.py`, `response.py`, `score.py`, `errors.py`
  - `app/services/anomaly_service.py` — orchestrates contract version checks, graph building, feature extraction, and scoring
- **Graph, Features & Model Inference (`app/graph/`, `app/models/`):**
  - `app/graph/builder.py` — `SupplyChainGraphBuilder`, `BuiltSupplyChainGraph`, `is_unexpected_tier_transition`
  - `app/graph/features.py` — `TRANSACTION_FEATURE_NAMES` (12), `GRAPH_ONLY_FEATURE_NAMES` (11), `GRAPH_ENHANCED_FEATURE_NAMES` (23), `extract_features_from_graph`
  - `app/models/loader.py` — `ModelRegistry` & `LoadedModelBundle`
  - `app/models/predictor.py` — `ModelPredictor`, `map_score_to_severity`, grounded classification, z-score feature attribution, SHA-256 `fingerprint` generation
- **Training, Evaluation, Artifacts & Sample Data:**
  - `training/dataset/scenarios.py` & `generator.py`
  - `training/preprocessing/pipeline.py`
  - `training/experiments/runner.py`, `baseline/run_baseline.py`, `graph_enhanced/run_graph_enhanced.py`
  - `training/evaluation/metrics.py` & `experiment_results.json`
  - `training/train.py`
  - `artifacts/model_v1/metadata.json` & `model_bundle.joblib` (`9,911,707` bytes)
  - `data/sample/sample_snapshot.json` & `sample_labels.csv`
- **Automated Tests (`tests/`):**
  - `tests/unit/test_dataset.py`
  - `tests/unit/test_graph.py`
  - `tests/unit/test_model.py`
  - `tests/api/test_api_contract.py`
  - `tests/integration/test_end_to_end_pipeline.py`

### `docs/ai/` (Research, Dataset, Evaluation, Integration & Model Card)
- `docs/ai/README.md`
- `docs/ai/research-methodology.md`
- `docs/ai/dataset-documentation.md`
- `docs/ai/evaluation-report.md`
- `docs/ai/integration-guide.md`
- `docs/ai/model-card.md`
- `docs/ai/FINAL_AI_MODULE_DOCUMENTATION.md` (this combined reference)

---

## 3. MariaDB Schema Reconciliation & Dataset Strategy

All request schemas were reconciled directly against M9 migrations (`003`–`028`) and services (`shipment.service.js`, `verification.service.js`, `investigator.service.js`):
- `organizations.type`: `'manufacturer' | 'distributor' | 'wholesaler' | 'pharmacy'` (`021_seed_category_policies.sql`)
- `organizations.pharmacy_classification`: `'NOT_APPLICABLE' | 'PRIVATE_COMMERCIAL' | 'GOVERNMENT'` (government hospitals use `type='pharmacy'` + `pharmacy_classification='GOVERNMENT'`)
- `packages.allocation_type`: `'COMMERCIAL' | 'GOVERNMENT'` (case-insensitive normalization in Pydantic)
- `packages.status`: `'available' | 'in_transit' | 'accepted' | 'quarantined' | 'dispensed' | 'rejected' | 'missing'`
- `traceability_events.event_type`: `PACKAGE_SERIALIZED`, `DISPATCHED`, `RECEIVING_ACCEPTED`, `RECEIVING_DAMAGED`, `RECEIVING_REJECTED`, `RECEIVING_MISSING`, `RECONCILIATION_CLOSED`, `REJECTED_HANDOVER`

### Synthetic Dataset Splits (Entity-Disjoint & Temporally Separated, `seed=42`)
| Split | Seed | Time Window (2026) | Packages | Anomalies | Rate | Events | Shipments | Organizations |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `train` | `42` | Aug 01 – Sep 05 | `4,000` | `804` | `20.10%` | `27,616` | `11,808` | `110` |
| `val` | `1042` | Sep 10 – Oct 15 | `1,500` | `294` | `19.60%` | `10,464` | `4,482` | `40` |
| `test` | `2042` | Oct 20 – Nov 24 | `2,000` | `422` | `21.10%` | `13,912` | `5,956` | `55` |
| `sample` | `5042` | Nov 01 – Dec 06 | `80` | `14` | `17.50%` | — | — | — |

Seven scenarios are modeled with realistic overlap (`12%` legitimate 5-hop sub-wholesaler commercial transfers, `12%` legitimate government allocations including direct routes, `0.8%` benign handling damage, `0–3` benign consumer scans):
- `A_NORMAL` (`0`), `B_DUPLICATE_VERIFICATION` (`1`), `C_ABNORMAL_CUSTODY` (`1`), `D_GOVERNMENT_DIVERSION` (`1`), `E_SHIPMENT_ANOMALY` (`1`), `F_SUSPICIOUS_CLUSTER` (`1`), `G_ABNORMAL_TRANSIT` (`1`).

---

## 4. NetworkX Graph & 23-Feature Pipeline

`SupplyChainGraphBuilder` builds:
1. **Heterogeneous Knowledge Graph (`nx.MultiDiGraph`):** `org:<ref>`, `batch:<ref>`, `pkg:<ref>`, `ship:<ref>` nodes with `PRODUCES`, `CONTAINS`, `CUSTODIES`, `DISPATCHES`, `RECEIVES`, `INCLUDES`, `TRANSFERS_TO`, and `ALLOCATES` edges.
2. **Organization Interaction Graph (`nx.DiGraph`):** Tracks shipment counts, discrepancy counts, unique packages per `(u, v)` corridor, NetworkX `betweenness_centrality`, and 2-cycle reciprocity (`u → v` and `v → u`).

| Group | Count | Features |
| :--- | :---: | :--- |
| **Transaction-Only Baseline** | `12` | `verify_count`, `verify_burst_rate`, `event_count`, `dispatch_count`, `receive_accepted_count`, `discrepancy_event_count`, `dispatch_receive_imbalance`, `is_government_allocation`, `mean_transit_hours`, `min_transit_hours`, `max_transit_hours`, `terminal_anomaly_status` |
| **Graph-Only Additions** | `11` | `custodian_betweenness_centrality`, `max_path_betweenness_centrality`, `org_path_length`, `unexpected_tier_transitions`, `has_cycle_or_reverse_flow`, `missing_upstream_custody_chain`, `gov_commercial_graph_mismatch`, `path_edge_discrepancy_rate` *(leave-one-out)*, `ego_neighbor_anomaly_signal` *(leave-one-out)*, `org_reciprocity_cycle_score`, `org_out_in_degree_ratio` |

---

## 5. Experimental Evaluation Results (`test` Split, 2,000 Packages)

All models were trained on `train`, tuned/thresholded exclusively on `val`, and evaluated once on the unseen `test` split (`experiment_results.json`, runtime `49.43s` end-to-end):

| Experiment & Model | Features | Threshold | Precision | Recall | F1 | ROC-AUC | PR-AUC | FPR (Normal) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Exp 1A:** Transaction-Only `IsolationForest` | 12 | `0.32` | `0.6272` | `0.6896` | `0.6569` | `0.9149` | `0.7101` | `0.1096` |
| **Exp 2A:** Graph-Enhanced `IsolationForest` (Single) | 23 | `0.43` | `0.6953` | `0.6327` | `0.6625` | `0.9152` | `0.7518` | `0.0741` |
| **Exp 2B:** Graph-Enhanced Dual-Subspace `IsolationForest` | 23 | `0.63` | `0.7902` | `0.5711` | `0.6630` | `0.9060` | `0.7451` | `0.0406` |
| **Exp 1B:** Transaction-Only `RandomForest` | 12 | `0.56` | `0.8826` | `0.8910` | `0.8868` | `0.9835` | `0.9562` | `0.0317` |
| **Exp 2C:** Graph-Enhanced `RandomForest` | 23 | `0.48` | `1.0000` | `0.9905` | `0.9952` | `1.0000` | `1.0000` | `0.0000` |
| **Production:** Hybrid (`0.75 * Graph-RF + 0.25 * Dual-IF`) | 23 | `0.47` | **`1.0000`** | **`0.9858`** | **`0.9928`** | **`0.9999`** | **`0.9998`** | **`0.0000`** |

### Per-Scenario Test Recall (`test` Split)
| Scenario | Count | Exp 1A (TX-IF) | Exp 1B (TX-RF) | Exp 2B (Dual-IF) | Production Hybrid |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `B_DUPLICATE_VERIFICATION` | 82 | `0.8049` | `1.0000` | `0.4390` | **`1.0000`** |
| `C_ABNORMAL_CUSTODY` | 62 | `0.8387` | `0.8548` | `0.8548` | **`1.0000`** |
| `D_GOVERNMENT_DIVERSION` | 93 | `0.2796` | `0.7204` | `0.3118` | **`1.0000`** |
| `E_SHIPMENT_ANOMALY` | 61 | `1.0000` | `1.0000` | `1.0000` | **`1.0000`** |
| `F_SUSPICIOUS_CLUSTER` | 61 | `0.8197` | `0.8197` | `0.7049` | **`0.9016`** |
| `G_ABNORMAL_TRANSIT` | 63 | `0.5714` | `1.0000` | `0.3016` | **`1.0000`** |

**Production Test Confusion Matrix:** `TN = 1,578`, `FP = 0`, `FN = 6` (all 6 in subtle non-cyclic `F_SUSPICIOUS_CLUSTER` paths), `TP = 416`.

---

## 6. FastAPI API Contract & Express Integration

### Implemented Endpoints
| Method | Endpoint | Auth Header | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | None | Liveness probe (`{"status": "ok"}`) |
| `GET` | `/ready` | None | Readiness probe (`200` when `model_v1` loaded; `503 MODEL_NOT_READY` otherwise) |
| `POST` | `/v1/analyze` | `Authorization: Bearer <token>` or `X-AI-Service-Token` | Handover v1.0 snapshot graph analysis returning ranked predictions, grounded evidence, feature attributions, and SHA-256 `fingerprint`s |
| `GET` | `/api/v1/health` | None | Express `checkAiHealth()` probe (`{status, service, version, model_loaded}`) |
| `POST` | `/api/v1/score` | `X-AI-Service-Token` or `Authorization: Bearer <token>` | Express `scorePackageWithAi()` single-package scoring (`risk_score`, `raw_probability`, `baseline_risk_score`, `risk_level`, `is_anomalous_pattern`, `signals`, `feature_summary`, `decision_support_notice`) |
| `POST` | `/api/v1/score/batch` | `X-AI-Service-Token` or `Authorization: Bearer <token>` | Express `scoreBatchWithAi()` batch scoring (`{count, results}`) |

### Error Handling & Security Controls
- `400 PAYLOAD_TOO_LARGE` (request-size guard), `401 INVALID_OR_MISSING_TOKEN`, `409 UNSUPPORTED_CONTRACT_VERSION`, `422 VALIDATION_ERROR`, `500 INTERNAL_INFERENCE_ERROR` (no stack traces or secrets), `503 MODEL_NOT_READY`.
- Severity mapping: `LOW` (`< 0.55`), `MEDIUM` (`0.55–0.719`), `HIGH` (`0.72–0.859`), `CRITICAL` (`>= 0.86`).
- `score_semantics`: `"normalized_anomaly_score_not_probability"`.

---

## 7. Verification Summary

- **`pytest` Automated Suite:** **18/18 passed** (`tests/unit/`, `tests/api/`, `tests/integration/`) after all final edits.
- **Live `uvicorn` HTTP Smoke Test:** Verified real server startup on port `8019` (`LIVE_HEALTH=ok`, `READY=ready`, `COMPAT_MODEL_LOADED=True`, `POST /api/v1/score` returned `risk_score=77`, `baseline_risk_score=75`, `risk_level=HIGH`).

---

## 8. Commands to Run Locally

```powershell
cd "D:\diu\9 capston project\pharmatraceAI\ai-service"
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
# Set AI_SERVICE_TOKEN in .env to match Express server/.env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run tests or regenerate/retrain:
```powershell
pytest -v
python -m training.dataset.generator
python -m training.train
```

---

## 9. Remaining Git & Team Handover Actions

1. **Commit & Push (`ai-module`):** All changes are currently staged/untracked locally on `ai-module`. Commit using your verified Git author (`Shakil Shad Noyan <shakilshad3089@gmail.com>`) and push to `origin/ai-module` when ready.
2. **Pull Request & Merge:** Open a PR to integrate `ai-module` with Marwan's `ai-module-marwan` (which already contains `server/src/services/ai.service.js`, migrations `029`/`030`, and React UI hooks).
3. **Full-Stack Live Demo:** Start MariaDB (XAMPP) + `server/` + `client/` + `ai-service/` together and verify investigator alerts in the browser.
