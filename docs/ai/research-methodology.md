# PharmaTrace AI — AI Research Methodology

## 1. Research Problem Definition

PharmaTrace AI targets suspicious activity detection in Bangladesh's multi-tier pharmaceutical distribution ecosystem (`Manufacturer → Distributor → Wholesaler → Pharmacy → Public Verification`). While the existing Express/MariaDB application provides deterministic rule-based screening in `server/src/services/investigator.service.js` (covering duplicate scan thresholds, shipment missing/damaged/rejected dispositions, direct government-custody mismatches, missing upstream dispatches, and quarantined package movements), isolated per-package checks miss relational and structural patterns across connected organizations, batches, and shipments.

**Research Question:**
> *Does enriching package-level transaction features with NetworkX supply-chain graph features improve detection of suspicious pharmaceutical supply-chain behavior compared with a transaction-only baseline?*

## 2. Supply-Chain Graph Schema

`app/graph/builder.py` (`SupplyChainGraphBuilder`) constructs two complementary NetworkX graphs from each normalized snapshot:

1. **Heterogeneous Knowledge Graph (`nx.MultiDiGraph`)**:
   - **Nodes:** `organization` (`org:<ref>`), `batch` (`batch:<ref>`), `package` (`pkg:<ref>`), `shipment` (`ship:<ref>`).
   - **Directed Edges:**
     - `PRODUCES` (`organization → batch`)
     - `CONTAINS` (`batch → package`)
     - `CUSTODIES` (`organization → package`)
     - `DISPATCHES` (`organization → shipment`)
     - `RECEIVES` (`shipment → organization`)
     - `INCLUDES` (`shipment → package`)
     - `TRANSFERS_TO` (`actor_org → target_org`, reconciled with `DISPATCHED` vs `RECEIVING_*` event semantics in `shipment.service.js`)
     - `ALLOCATES` (`package → intended_pharmacy_org`)

2. **Organization Interaction Graph (`nx.DiGraph`)**:
   - **Nodes:** Supply-chain organizations (`manufacturer`, `distributor`, `wholesaler`, `pharmacy`).
   - **Directed Edges `(u, v)`:** Aggregated shipments and transfers between organizations, tracking shipment counts, discrepancy counts, unique traversed packages, and 2-cycle reciprocity (`u → v` and `v → u`).

## 3. Feature Engineering Pipeline

`app/graph/features.py` extracts two aligned, leakage-free feature sets:

- **Transaction-Only Baseline (`12` features):**
  `verify_count`, `verify_burst_rate`, `event_count`, `dispatch_count`, `receive_accepted_count`, `discrepancy_event_count`, `dispatch_receive_imbalance`, `is_government_allocation`, `mean_transit_hours`, `min_transit_hours`, `max_transit_hours`, `terminal_anomaly_status`.
- **Graph-Only Features (`11` additional features, `23` total in Graph-Enhanced suite):**
  `custodian_betweenness_centrality`, `max_path_betweenness_centrality`, `org_path_length`, `unexpected_tier_transitions`, `has_cycle_or_reverse_flow`, `missing_upstream_custody_chain`, `gov_commercial_graph_mismatch`, `path_edge_discrepancy_rate` (leave-one-out), `ego_neighbor_anomaly_signal` (leave-one-out), `org_reciprocity_cycle_score`, `org_out_in_degree_ratio`.

All neighborhood and edge-discrepancy graph features exclude the target package itself (leave-one-out) to prevent target leakage.

## 4. Model Selection & Experimental Design

Two modeling paradigms are evaluated identically across the Transaction-Only (12 features) and Graph-Enhanced (23 features) feature sets:

1. **Unsupervised Anomaly Detection (`IsolationForest`)**:
   - Standard single-space `IsolationForest` (300–400 trees) and a **Dual-Subspace Graph-Enhanced Isolation Forest** (`TX-IF` on 12 transaction features + `Graph-IF` on 11 graph features, combined via `max(score_tx, score_graph)`) to avoid high-dimensional subspace dilution while remaining 100% unsupervised during training.
   - Scores are normalized to `[0.0, 1.0]` using training-split 1st and 99.5th percentiles (`normalized_anomaly_score_not_probability`).
2. **Supervised Benchmark (`RandomForestClassifier`)**:
   - Balanced Random Forest benchmark (`250` trees, `max_depth=12`) evaluated on the same entity-disjoint and temporally separated splits when ground-truth synthetic labels are available.

A Graph Neural Network (GNN) was intentionally *not* adopted because the current dataset is synthetic, tabular-plus-graph features on NetworkX directly explain every prediction in terms of domain indicators, and experimental results confirm that graph-enhanced tree ensembles already achieve strong generalization without deep-learning opacity.

## 5. Human-in-the-Loop Regulatory Boundaries

AI outputs are **investigation-support signals only**. Predictions never modify MariaDB `packages.status`, `shipments.status`, custody, or organization accounts automatically; authorized Investigation Officers review ranked alerts and grounded evidence through the Express/React Investigator workflow.
