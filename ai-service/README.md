# PharmaTrace AI — AI/ML Anomaly Detection Microservice (`ai-service`)

- **Owner:** Shakil Shad Noyan (ID: 232-35-546) — Machine Learning & Data Science Engineer
- **Branch:** `ai-module`
- **Tested Python Version:** `Python 3.12.1`

## 1. Overview

`ai-service` is an independently runnable **Python FastAPI** microservice that constructs a NetworkX supply-chain graph from normalized PharmaTrace snapshots and scores packages using a trained **Hybrid Graph-Enhanced Anomaly Detection Model** (combining a Graph-Enhanced Random Forest and a Dual-Subspace Unsupervised Isolation Forest).

Express acts as the sole caller and authoritative MariaDB owner (`server/` → `POST /v1/analyze`). FastAPI never connects directly to MariaDB.

## 2. Directory Layout

```text
ai-service/
├── app/
│   ├── main.py                  # FastAPI app, lifespan model loader, error handlers
│   ├── api/v1/
│   │   ├── health.py            # GET /health, GET /ready
│   │   └── inference.py         # POST /v1/analyze (Bearer-authenticated)
│   ├── core/
│   │   ├── config.py            # Pydantic Settings (.env)
│   │   ├── security.py          # Constant-time Bearer token check
│   │   └── logging.py           # Secret-safe structured logging
│   ├── schemas/                 # Reconciled M9 request, response, error schemas
│   ├── graph/
│   │   ├── builder.py           # NetworkX MultiDiGraph + Org DiGraph builder
│   │   └── features.py          # 12 transaction + 11 graph-derived features
│   ├── models/
│   │   ├── loader.py            # Startup artifact loader (artifacts/model_v1)
│   │   └── predictor.py         # Scoring, severity mapping, feature attributions
│   └── services/
│       └── anomaly_service.py   # Analysis orchestration
├── training/
│   ├── dataset/                 # Reproducible synthetic generator (7 scenarios)
│   ├── preprocessing/           # Snapshot-to-feature pipeline
│   ├── experiments/
│   │   ├── baseline/            # Experiment 1: Transaction-only baseline
│   │   ├── graph_enhanced/      # Experiment 2: Transaction + graph features
│   │   └── runner.py            # Shared leakage-free training/eval protocol
│   ├── evaluation/              # Metrics & experiment_results.json
│   └── train.py                 # End-to-end training & artifact saver
├── data/sample/                 # Verified 80-package sample payload
├── artifacts/model_v1/          # Trained model_bundle.joblib + metadata.json
├── tests/                       # Unit, API contract, and integration suites
├── requirements.txt             # Pinned Python dependencies
├── pyproject.toml               # Pytest configuration
└── .env.example                 # Safe configuration template
```

## 3. Local Setup & Running FastAPI

```powershell
cd ai-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit AI_SERVICE_TOKEN in .env to match Express AI_SERVICE_TOKEN
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify probes & endpoints:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

Supported API endpoints:
- `GET /health`, `GET /ready`, `POST /v1/analyze` (Handover v1.0 Snapshot Analysis API)
- `GET /api/v1/health`, `POST /api/v1/score`, `POST /api/v1/score/batch` (Express `ai.service.js` Compatibility API)

OpenAPI interactive docs: `http://127.0.0.1:8000/docs`

## 4. Reproducing Dataset Generation, Training & Tests

```powershell
# 1. Generate entity-disjoint train / val / test synthetic datasets
python -m training.dataset.generator

# 2. Train baseline vs graph-enhanced models and save artifacts/model_v1
python -m training.train

# 3. Run all unit, API contract, and integration tests
pytest -v
```

## 5. Documentation

Detailed research, dataset, evaluation, integration, and model-card documentation live in `docs/ai/`:
- [`docs/ai/research-methodology.md`](../docs/ai/research-methodology.md)
- [`docs/ai/dataset-documentation.md`](../docs/ai/dataset-documentation.md)
- [`docs/ai/evaluation-report.md`](../docs/ai/evaluation-report.md)
- [`docs/ai/integration-guide.md`](../docs/ai/integration-guide.md)
- [`docs/ai/model-card.md`](../docs/ai/model-card.md)
