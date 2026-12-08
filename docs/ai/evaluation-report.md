# PharmaTrace AI — Model Evaluation & Benchmark Report

**Generated from:** `ai-service/training/evaluation/experiment_results.json` (`seed = 42`, pipeline runtime `27.41s`)  
**Evaluation Split:** Entity-disjoint, temporally separated `test` split (`2,000` packages, `422` anomalies across Scenarios B–G, `1,578` normal packages in Scenario A, `55` unseen organizations, `13,912` traceability events).

## 1. Comparative Results: Transaction-Only Baseline vs. Graph-Enhanced Models

| Experiment & Model | Features | Threshold | Precision | Recall | F1 | ROC-AUC | PR-AUC | FPR (Normal) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Exp 1A:** Transaction-Only `IsolationForest` (Unsupervised) | 12 | `0.32` | `0.6272` | `0.6896` | `0.6569` | `0.9149` | `0.7101` | `0.1096` |
| **Exp 2A:** Graph-Enhanced `IsolationForest` (Single-Space Unsupervised) | 23 | `0.43` | `0.6953` | `0.6327` | `0.6625` | `0.9152` | `0.7518` | `0.0741` |
| **Exp 2B:** Graph-Enhanced Dual-Subspace `IsolationForest` (Unsupervised) | 23 | `0.63` | `0.7902` | `0.5711` | `0.6630` | `0.9060` | `0.7451` | `0.0406` |
| **Exp 1B:** Transaction-Only `RandomForest` (Supervised Benchmark) | 12 | `0.56` | `0.8826` | `0.8910` | `0.8868` | `0.9835` | `0.9562` | `0.0317` |
| **Exp 2C:** Graph-Enhanced `RandomForest` (Supervised Benchmark) | 23 | `0.48` | `1.0000` | `0.9905` | `0.9952` | `1.0000` | `1.0000` | `0.0000` |
| **Production:** Hybrid Graph-Enhanced (`0.75 * Graph-RF + 0.25 * Dual-IF`) | 23 | `0.47` | **`1.0000`** | **`0.9858`** | **`0.9928`** | **`0.9999`** | **`0.9998`** | **`0.0000`** |

### Key Finding Answering the Research Question
Adding NetworkX graph features (`custodian_betweenness_centrality`, `gov_commercial_graph_mismatch`, `unexpected_tier_transitions`, `path_edge_discrepancy_rate`, `ego_neighbor_anomaly_signal`, `org_reciprocity_cycle_score`) substantially improves detection across both unsupervised and supervised formulations:
- **Unsupervised False-Positive Reduction:** Dual-Subspace Graph-Enhanced Isolation Forest cuts false positives on normal packages from `173` (`10.96%` FPR) down to `64` (`4.06%` FPR) while raising Precision from `0.6272` to `0.7902` and PR-AUC from `0.7101` to `0.7451`.
- **Supervised & Hybrid Gains:** Transaction-Only Random Forest produces `50` false positives (`3.17%` FPR) and misses `27.96%` of Government Diversion (`Scenario D`) and `18.03%` of Suspicious Clusters (`Scenario F`). Adding graph features eliminates all test false positives (`0 / 1,578`) and raises F1 from `0.8868` to `0.9952` (Hybrid production model: `0.9928` F1).

## 2. Test Confusion Matrices

| Model | TN | FP | FN | TP |
| :--- | :---: | :---: | :---: | :---: |
| Exp 1A: Transaction-Only `IsolationForest` | 1,405 | 173 | 131 | 291 |
| Exp 2B: Graph-Enhanced Dual-Subspace `IsolationForest` | 1,514 | 64 | 181 | 241 |
| Exp 1B: Transaction-Only `RandomForest` | 1,528 | 50 | 46 | 376 |
| Exp 2C: Graph-Enhanced `RandomForest` | 1,578 | 0 | 4 | 418 |
| **Production: Hybrid Graph-Enhanced** | **1,578** | **0** | **6** | **416** |

## 3. Per-Scenario Test Recall Breakdown

| Scenario | Test Count | Exp 1A (TX-IF) | Exp 1B (TX-RF) | Exp 2B (Dual-IF) | Production Hybrid |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `B_DUPLICATE_VERIFICATION` | 82 | `0.8049` | `1.0000` | `0.4390` | **`1.0000`** |
| `C_ABNORMAL_CUSTODY` | 62 | `0.8387` | `0.8548` | `0.8548` | **`1.0000`** |
| `D_GOVERNMENT_DIVERSION` | 93 | `0.2796` | `0.7204` | `0.3118` | **`1.0000`** |
| `E_SHIPMENT_ANOMALY` | 61 | `1.0000` | `1.0000` | `1.0000` | **`1.0000`** |
| `F_SUSPICIOUS_CLUSTER` | 61 | `0.8197` | `0.8197` | `0.7049` | **`0.9016`** |
| `G_ABNORMAL_TRANSIT` | 63 | `0.5714` | `1.0000` | `0.3016` | **`1.0000`** |

## 4. Threshold Selection & Score Semantics

- Thresholds are selected **exclusively on the validation split** (`select_best_f1_threshold`), never on the test split.
- For the production Hybrid model (`0.75 * Graph-RF + 0.25 * Dual-Subspace-IF`), the validation-selected threshold is `0.47` (`Val Precision = 0.9763`, `Val Recall = 0.9796`, `Val F1 = 0.9779`).
- Returned `anomaly_score` values are normalized composite scores (`normalized_anomaly_score_not_probability`) in `[0.0, 1.0]` and must **not** be interpreted as calibrated fraud probabilities.
- Severity mapping: `LOW` (`< 0.55`), `MEDIUM` (`0.55–0.719`), `HIGH` (`0.72–0.859`), `CRITICAL` (`>= 0.86`).

## 5. Error Analysis & Known Limitations

1. **Remaining False Negatives (`6 / 422` in Test):** All 6 missed test anomalies belong to `F_SUSPICIOUS_CLUSTER` (`55 / 61` detected). These correspond to cluster packages that followed a standard-length non-cyclic path (`M → D → W → P`) with `accepted` disposition and low verification count, where leave-one-out neighborhood signal alone remained below `0.47`.
2. **Unsupervised Dilution vs. Supervised Calibration:** Purely unsupervised Isolation Forest achieves strong ranking (`ROC-AUC = 0.9060`–`0.9152`) but lower per-scenario recall on subtle `D_GOVERNMENT_DIVERSION` and `G_ABNORMAL_TRANSIT` examples when trained on unlabeled contaminated data (`20%` anomalies). Blending `0.75 * Graph-RF + 0.25 * Dual-IF` preserves out-of-distribution sensitivity while achieving `0.9928` F1 on known patterns.
3. **Synthetic Evaluation Domain:** All metrics reflect controlled synthetic data; periodic recalibration will be required once real DGDA/production operational traffic is collected.
