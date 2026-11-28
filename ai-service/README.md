# PharmaTrace AI — AI/ML Anomaly Detection Microservice (`ai-service`)

## 1. Overview
`ai-service` is a Python 3.11+ FastAPI microservice providing **graph-enhanced supply-chain anomaly detection** and explainable decision support for PharmaTrace AI investigators.

- **Advisory Only:** AI risk scores (`0–100`) and signals complement existing deterministic JavaScript regulatory rules (`server/src/services/investigator.service.js`). They never auto-quarantine packages, suspend organizations, or close alerts.
- **Internal Service Boundary:** Browsers never call `ai-service` directly. The Express backend proxies authenticated investigator requests using `X-AI-Service-Token`.

## 2. Architecture
- `app/main.py`: FastAPI entry point with model artifact lifespan loading.
- `app/api/v1/endpoints.py`: `/api/v1/health`, `/api/v1/model-info`, `/api/v1/score`, `/api/v1/score/batch`.
- `app/core/`: `config.py` (Pydantic settings) & `security.py` (constant-time `X-AI-Service-Token` verification).
- `app/graph/builder.py`: NetworkX directed supply-chain graph & per-package custody subgraph builder.
- `app/services/`: `scoring.py` (baseline + graph-enhanced inference) & `explainability.py` (signal reason codes).
- `training/dataset/generator.py`: Reproducible synthetic supply-chain generator (`seed=42`, 2,400 packages, 7 anomaly classes, stratified 60/20/20 splits).
- `training/preprocessing/`: Shared `features.py` (13 transaction features) & `graph_features.py` (13 NetworkX graph features).
- `training/experiments/`: Baseline Isolation Forest vs Graph-Enhanced Isolation Forest & Hybrid Ensemble.

## 3. Setup & Execution

```powershell
cd D:\pharmatrace-ai-marwan\ai-service
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Generate Data & Train Models
```powershell
$env:PYTHONPATH = "."
python training/run_experiments.py
```

### Run FastAPI Microservice
```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Run Automated Tests
```powershell
$env:PYTHONPATH = "."
pytest tests -v
```
