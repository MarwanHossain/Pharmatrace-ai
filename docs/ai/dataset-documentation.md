# PharmaTrace AI — Synthetic Dataset & MariaDB Mapping Documentation

## 1. MariaDB Schema Reconciliation

The AI request contract (`POST /v1/analyze`) is reconciled with the actual M9 MariaDB migrations (`server/src/database/migrations/003` through `028`) and services (`shipment.service.js`, `verification.service.js`, `investigator.service.js`):

| Snapshot Entity | MariaDB Source Table | Key Reconciled Fields |
| :--- | :--- | :--- |
| `organizations` | `organizations` (`003`, `021`) | `organization_ref` (`id`), `organization_type` (`manufacturer`, `distributor`, `wholesaler`, `pharmacy`), `pharmacy_classification` (`NOT_APPLICABLE`, `PRIVATE_COMMERCIAL`, `GOVERNMENT`), `status` (`active`, `suspended`, `decommissioned`) |
| `batches` | `batches` (`013`) | `batch_ref` (`id`), `product_ref` (`product_id`), `manufacturer_org_ref` (`manufacturer_id`), `release_status`, `quantity` |
| `government_allocations` | `government_allocations` (`014`) | `allocation_ref` (`id`), `batch_ref` (`batch_id`), `intended_pharmacy_org_ref`, `authorized_route_type` (`STANDARD_FOUR_TIER`, `DIRECT_DISTRIBUTOR_TO_PHARMACY`, `DIRECT_MANUFACTURER_TO_PHARMACY`) |
| `packages` | `packages` (`016`) | `package_ref` (`serial`), `batch_ref` (`batch_id`), `status` (`available`, `in_transit`, `accepted`, `quarantined`, `dispensed`, `rejected`, `missing`), `custodian_org_ref`, `verify_count`, `allocation_type` (`COMMERCIAL`, `GOVERNMENT`) |
| `shipments` | `shipments` (`017`) | `shipment_ref` (`ref`), `from_org_ref`, `to_org_ref`, `status`, `allocation_scope`, `dispatched_at`, `received_at` |
| `shipment_packages` | `shipment_packages` (`017`) | `shipment_ref`, `package_ref`, `disposition_status` (`outstanding`, `accepted`, `damaged`, `missing`, `rejected`) |
| `events` | `traceability_events` (`018`) | `event_ref` (`id`), `event_type` (`PACKAGE_SERIALIZED`, `DISPATCHED`, `RECEIVING_ACCEPTED`, `RECEIVING_DAMAGED`, `RECEIVING_REJECTED`, `RECEIVING_MISSING`, `REJECTED_HANDOVER`), `package_ref`, `shipment_ref`, `actor_org_ref`, `target_org_ref`, `occurred_at` |

Note: No personal user identifiers, passwords, tokens, or raw document files are included in AI payloads.

## 2. Controlled Synthetic Data Generator (`training/dataset/generator.py`)

Because production DGDA pharmaceutical datasets are not yet deployed, the primary dataset is generated systematically using reproducible NumPy/Faker seeds (`--seed 42`) across seven realistic supply-chain scenarios:

| Code | Scenario | Label | Description & Overlap Design |
| :--- | :--- | :---: | :--- |
| `A_NORMAL` | Normal Supply Chain | `0` | Standard 4-tier commercial flows (plus 12% legitimate 5-hop sub-wholesaler paths), legitimate `GOVERNMENT` allocations (including authorized direct routes), 0–3 benign verification scans, and 0.8% rare handling damage. |
| `B_DUPLICATE_VERIFICATION` | Suspicious Duplicate Verification | `1` | High-frequency (7–21) and moderate borderline (4–7) verification bursts suggestive of cloned QR/serial usage. |
| `C_ABNORMAL_CUSTODY` | Abnormal Custody Relationship | `1` | Unallocated commercial tier skips (`Manufacturer → Pharmacy`), reverse-tier flows without `REJECTED_HANDOVER`, and shadow insertions lacking upstream events. |
| `D_GOVERNMENT_DIVERSION` | Government Medicine Diversion | `1` | `GOVERNMENT`-allocated packages entering `PRIVATE_COMMERCIAL` pharmacies or deviating from intended allocation destinations. |
| `E_SHIPMENT_ANOMALY` | Shipment Quantity & Outcome Anomaly | `1` | Concentrated missing/rejected receiving dispositions along compromised distributor-to-wholesaler corridors. |
| `F_SUSPICIOUS_CLUSTER` | Suspicious Organization Cluster | `1` | Colluding wholesalers/pharmacies forming reciprocal transfers and elevated neighborhood discrepancies (~55% have normal `accepted` package status and `0–2` verifications). |
| `G_ABNORMAL_TRANSIT` | Abnormal Transit Behavior | `1` | Implausibly rapid (`0.01–0.10h`) or severely delayed (`160–320h`) inter-organization transit legs. |

## 3. Split Summary & Anti-Leakage Controls

Splits are **both entity-disjoint (separate organization, batch, shipment, and package ID namespaces) and temporally separated**:

| Split | Seed | Time Window (2026) | Packages | Anomalies | Anomaly Rate | Events | Shipments | Organizations |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `train` | `42` | Aug 01 – Sep 05 | 4,000 | 804 | 20.10% | 27,616 | 11,808 | 110 |
| `val` | `1042` | Sep 10 – Oct 15 | 1,500 | 294 | 19.60% | 10,464 | 4,482 | 40 |
| `test` | `2042` | Oct 20 – Nov 24 | 2,000 | 422 | 21.10% | 13,912 | 5,956 | 55 |
| `sample` | `5042` | Nov 01 – Dec 06 | 80 | 14 | 17.50% | — | — | — |

## 4. External Dataset Assessment (`TRACE-X`)

`TRACE-X` was considered as a potential optional external reference. Because `TRACE-X` does not map directly to Bangladesh DGDA `government_allocations`, `pharmacy_classification` (`GOVERNMENT` vs `PRIVATE_COMMERCIAL`), or PharmaTrace M9's `traceability_events` semantics, no `TRACE-X` validation claims are made.
