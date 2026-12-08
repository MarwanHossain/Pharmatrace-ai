# Model Card — `pharmatrace-graph-anomaly-model` (`v1.0.0`)

## Model Details
- **Model Name:** `pharmatrace-graph-anomaly-model`
- **Version:** `1.0.0`
- **Architecture:** Hybrid Graph-Enhanced Anomaly Detection Ensemble (`0.75 * Graph-Enhanced RandomForest` + `0.25 * Dual-Subspace Unsupervised IsolationForest`) over 23 features (`12` transaction-level + `11` NetworkX supply-chain graph features).
- **Artifact Location:** `ai-service/artifacts/model_v1/model_bundle.joblib` & `metadata.json`
- **Developer / Owner:** Shakil Shad Noyan (ID: 232-35-546), Machine Learning & Data Science Engineer

## Intended Use
- **Primary Use:** Investigation-support triage for authorized PharmaTrace AI Drug Inspection & Enforcement Officers (`investigator` / `admin` roles) via internal Express-to-FastAPI inference (`POST /v1/analyze`).
- **Out-of-Scope Uses:** Automated legal accusations, autonomous suspension of pharmacy/wholesaler licenses, automatic mutation of MariaDB package/custody statuses, or direct browser-to-FastAPI calls.

## Training & Evaluation Data
- **Dataset:** Controlled synthetic Bangladesh pharmaceutical supply-chain snapshots generated reproducibly with `seed=42` (`training/dataset/generator.py`) covering 7 scenarios (`A_NORMAL` plus `B`–`G` threat scenarios).
- **Split Separation:** Entity-disjoint and temporally separated splits: `train` (`4,000` packages, Aug 2026), `val` (`1,500` packages, Sep–Oct 2026), `test` (`2,000` packages, Oct–Nov 2026).

## Performance Summary (Unseen `test` Split)
- **Precision:** `1.0000`
- **Recall:** `0.9858`
- **F1-score:** `0.9928`
- **ROC-AUC / PR-AUC:** `0.9999` / `0.9998`
- **False Positive Rate (Scenario A):** `0.0000` (`0 / 1,578`)
- **Score Threshold:** `0.47` (selected on `val` split)

## Explainability & Grounding
Every prediction returned by `POST /v1/analyze` includes:
- `anomaly_score` (`[0.0, 1.0]`, `normalized_anomaly_score_not_probability`)
- `severity` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`)
- `anomaly_type` and `suggested_alert_type` (mapped to `investigation_alerts.alert_type`)
- `contributing_features` (top feature deviations normalized to `[0.0, 1.0]`)
- `evidence` (`package_refs`, `organization_refs`, `shipment_refs`, `event_refs` verified to exist in the input snapshot)
- `fingerprint` (deterministic SHA-256 deduplication key)

## Ethical Considerations & Limitations
- **Decision-Support Only:** Flagged packages represent statistical and structural anomalies requiring human verification by an Investigation Officer.
- **Synthetic Data Boundary:** Real-world supply-chain distributions may contain operational edge cases (e.g., batch recalls, legitimate emergency transfers) not modeled in synthetic Scenario A; thresholds (`ANOMALY_SCORE_THRESHOLD`) should be monitored and recalibrated against production feedback.
