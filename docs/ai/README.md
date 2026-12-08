# PharmaTrace AI — AI/ML Research & Integration Documentation

This directory contains the research methodology, dataset mapping, benchmark evaluation, FastAPI integration contract, and model card authored by the AI/ML teammate (`Shakil Shad Noyan`, ID: `232-35-546`) on branch `ai-module`.

## Documentation Index & Status

| Document Section | Content & Scope | File | Status |
| :--- | :--- | :--- | :---: |
| **1. AI Research Documentation** | Problem definition, NetworkX graph schema, 23-feature engineering pipeline, baseline vs. graph-enhanced methodology, and human-in-the-loop boundaries. | [`research-methodology.md`](./research-methodology.md) | **Completed** |
| **2. Dataset Documentation** | MariaDB M9 schema reconciliation, 7 controlled synthetic scenarios (`A`–`G`), entity/time-disjoint split summary, and external dataset assessment. | [`dataset-documentation.md`](./dataset-documentation.md) | **Completed** |
| **3. Model Evaluation & Benchmarks** | Experimental comparison (Transaction-Only vs. Graph-Enhanced Isolation Forest & Random Forest + Production Hybrid), confusion matrices, per-scenario recall, and error analysis. | [`evaluation-report.md`](./evaluation-report.md) | **Completed** |
| **4. FastAPI Integration Documentation** | Express ↔ FastAPI architecture, Bearer auth, Contract v1.0 payload examples, MariaDB `investigation_alerts` mapping, and error codes. | [`integration-guide.md`](./integration-guide.md) | **Completed** |
| **5. Model Card** | Formal model card for `pharmatrace-graph-anomaly-model` `v1.0.0` covering intended use, metrics, explainability, and limitations. | [`model-card.md`](./model-card.md) | **Completed** |
