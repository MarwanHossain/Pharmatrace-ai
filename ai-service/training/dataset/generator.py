"""Reproducible synthetic pharmaceutical supply-chain dataset generator.

Generates entity-disjoint and temporally separated train/validation/test snapshots
compatible with the PharmaTrace AI MariaDB schema and FastAPI request contract v1.0.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from faker import Faker
import numpy as np
import pandas as pd

from app.schemas.request import (
    AnalysisWindow,
    AnalyzeRequest,
    BatchInput,
    GovernmentAllocationInput,
    OrganizationInput,
    PackageInput,
    ShipmentInput,
    ShipmentPackageInput,
    SupplyChainSnapshot,
    TraceabilityEventInput,
)
from training.dataset.scenarios import SCENARIO_SPECS


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_split_snapshot(
    split_name: str,
    n_packages: int,
    seed: int,
    base_time: datetime,
) -> tuple[AnalyzeRequest, pd.DataFrame]:
    """Generate a single reproducible, entity-isolated snapshot and ground-truth labels."""
    rng = np.random.default_rng(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)

    prefix = split_name.upper()[:3]

    # 1. Build disjoint organizations per split
    n_mfg = max(2, n_packages // 500)
    n_dist = max(2, n_packages // 400)
    n_whol = max(5, n_packages // 150)
    n_priv_pharm = max(8, n_packages // 80)
    n_gov_pharm = max(3, n_packages // 250)

    orgs: list[OrganizationInput] = []
    mfgs: list[OrganizationInput] = []
    dists: list[OrganizationInput] = []
    whols: list[OrganizationInput] = []
    priv_pharms: list[OrganizationInput] = []
    gov_pharms: list[OrganizationInput] = []

    for i in range(n_mfg):
        org = OrganizationInput(
            organization_ref=f"ORG-{prefix}-MFG-{i+1:03d}",
            organization_type="manufacturer",
            pharmacy_classification="NOT_APPLICABLE",
            status="active",
        )
        orgs.append(org)
        mfgs.append(org)

    for i in range(n_dist):
        org = OrganizationInput(
            organization_ref=f"ORG-{prefix}-DIST-{i+1:03d}",
            organization_type="distributor",
            pharmacy_classification="NOT_APPLICABLE",
            status="active",
        )
        orgs.append(org)
        dists.append(org)

    for i in range(n_whol):
        org = OrganizationInput(
            organization_ref=f"ORG-{prefix}-WHOL-{i+1:03d}",
            organization_type="wholesaler",
            pharmacy_classification="NOT_APPLICABLE",
            status="active",
        )
        orgs.append(org)
        whols.append(org)

    for i in range(n_priv_pharm):
        org = OrganizationInput(
            organization_ref=f"ORG-{prefix}-PPH-{i+1:03d}",
            organization_type="pharmacy",
            pharmacy_classification="PRIVATE_COMMERCIAL",
            status="active",
        )
        orgs.append(org)
        priv_pharms.append(org)

    for i in range(n_gov_pharm):
        org = OrganizationInput(
            organization_ref=f"ORG-{prefix}-GPH-{i+1:03d}",
            organization_type="pharmacy",
            pharmacy_classification="GOVERNMENT",
            status="active",
        )
        orgs.append(org)
        gov_pharms.append(org)

    # Dedicated suspicious cluster sub-network (Scenario F)
    cluster_whols = whols[-2:] if len(whols) >= 2 else whols
    cluster_pharms = priv_pharms[-2:] if len(priv_pharms) >= 2 else priv_pharms
    normal_whols = whols[:-2] if len(whols) > 2 else whols
    normal_priv_pharms = priv_pharms[:-2] if len(priv_pharms) > 2 else priv_pharms

    # Dedicated high-shrinkage corridor (Scenario E)
    shrink_dist = dists[-1]
    shrink_whol = normal_whols[-1]

    batches: list[BatchInput] = []
    gov_allocations: list[GovernmentAllocationInput] = []
    packages: list[PackageInput] = []
    shipments: list[ShipmentInput] = []
    shipment_packages: list[ShipmentPackageInput] = []
    events: list[TraceabilityEventInput] = []
    labels: list[dict[str, Any]] = []

    scenario_codes = list(SCENARIO_SPECS.keys())
    scenario_weights = [SCENARIO_SPECS[c].default_weight for c in scenario_codes]
    assigned_scenarios = rng.choice(scenario_codes, size=n_packages, p=scenario_weights)

    # Pre-create batches (approx 10 packages per batch)
    n_batches = max(7, n_packages // 10)
    batch_mfg_map: dict[str, str] = {}
    batch_alloc_map: dict[str, GovernmentAllocationInput] = {}
    for b_idx in range(n_batches):
        mfg = mfgs[int(rng.integers(0, len(mfgs)))]
        b_ref = f"BATCH-{prefix}-{b_idx+1:05d}"
        batches.append(
            BatchInput(
                batch_ref=b_ref,
                product_ref=f"PROD-{int(rng.integers(1, 15)):03d}",
                manufacturer_org_ref=mfg.organization_ref,
                release_status="Released",
                quantity=10,
            )
        )
        batch_mfg_map[b_ref] = mfg.organization_ref

    # Helper counters for unique IDs
    ship_counter = 0
    evt_counter = 0
    alloc_counter = 0

    def next_ship_ref() -> str:
        nonlocal ship_counter
        ship_counter += 1
        return f"SHIP-{prefix}-{ship_counter:06d}"

    def next_evt_ref() -> str:
        nonlocal evt_counter
        evt_counter += 1
        return f"EVT-{prefix}-{evt_counter:07d}"

    def add_hop(
        pkg_ref: str,
        from_org: str,
        to_org: str,
        start_dt: datetime,
        transit_hours: float,
        ship_status: str = "accepted",
        disposition: str = "accepted",
        alloc_scope: str = "COMMERCIAL_ONLY",
        receive_event_type: str = "RECEIVING_ACCEPTED",
        ship_ref_override: str | None = None,
    ) -> tuple[str, datetime]:
        s_ref = ship_ref_override or next_ship_ref()
        recv_dt = start_dt + timedelta(hours=transit_hours)

        shipments.append(
            ShipmentInput(
                shipment_ref=s_ref,
                from_org_ref=from_org,
                to_org_ref=to_org,
                status=ship_status,  # type: ignore[arg-type]
                allocation_scope=alloc_scope,
                package_count=1,
                dispatched_at=start_dt,
                received_at=recv_dt,
            )
        )
        shipment_packages.append(
            ShipmentPackageInput(
                shipment_ref=s_ref,
                package_ref=pkg_ref,
                disposition_status=disposition,  # type: ignore[arg-type]
                scanned_at_receiving=(disposition != "missing"),
            )
        )
        events.append(
            TraceabilityEventInput(
                event_ref=next_evt_ref(),
                event_type="DISPATCHED",
                package_ref=pkg_ref,
                shipment_ref=s_ref,
                actor_org_ref=from_org,
                target_org_ref=to_org,
                occurred_at=start_dt,
            )
        )
        events.append(
            TraceabilityEventInput(
                event_ref=next_evt_ref(),
                event_type=receive_event_type,
                package_ref=pkg_ref,
                shipment_ref=s_ref,
                actor_org_ref=to_org,
                target_org_ref=from_org,
                occurred_at=recv_dt,
            )
        )
        return s_ref, recv_dt

    # Group Scenario E and F into shared multi-package shipments to mirror real logistics
    shared_shrink_ship_ref: str | None = None
    shared_shrink_count = 0

    for idx in range(n_packages):
        scenario = str(assigned_scenarios[idx])
        spec = SCENARIO_SPECS[scenario]
        pkg_ref = f"PT-{prefix}-{idx+1:06d}"
        b_ref = batches[idx % len(batches)].batch_ref
        mfg_ref = batch_mfg_map[b_ref]

        t0 = base_time + timedelta(hours=float(rng.uniform(0, 24 * 20)))
        events.append(
            TraceabilityEventInput(
                event_ref=next_evt_ref(),
                event_type="PACKAGE_SERIALIZED",
                package_ref=pkg_ref,
                actor_org_ref=mfg_ref,
                occurred_at=t0,
            )
        )

        cur_t = t0 + timedelta(hours=float(rng.uniform(2, 16)))
        dist_ref = dists[int(rng.integers(0, len(dists)))].organization_ref
        whol_ref = normal_whols[int(rng.integers(0, len(normal_whols)))].organization_ref
        priv_ref = normal_priv_pharms[int(rng.integers(0, len(normal_priv_pharms)))].organization_ref
        gov_ref = gov_pharms[int(rng.integers(0, len(gov_pharms)))].organization_ref

        alloc_type = "COMMERCIAL"
        gov_alloc_ref: str | None = None
        pkg_status = "accepted"
        verify_count = 0
        custodian = priv_ref
        last_ship_ref: str | None = None

        if scenario == "A_NORMAL":
            is_legit_gov = rng.random() < 0.12
            if is_legit_gov:
                alloc_type = "GOVERNMENT"
                alloc_counter += 1
                gov_alloc_ref = f"ALLOC-{prefix}-{alloc_counter:05d}"
                route_choice = rng.choice(
                    ["STANDARD_FOUR_TIER", "DIRECT_DISTRIBUTOR_TO_PHARMACY", "DIRECT_MANUFACTURER_TO_PHARMACY"],
                    p=[0.5, 0.35, 0.15],
                )
                gov_allocations.append(
                    GovernmentAllocationInput(
                        allocation_ref=gov_alloc_ref,
                        batch_ref=b_ref,
                        intended_pharmacy_org_ref=gov_ref,
                        authorized_route_type=str(route_choice),
                        authorized_distributor_org_ref=dist_ref,
                        authorized_wholesaler_org_ref=whol_ref,
                        status="ACTIVE",
                    )
                )
                if route_choice == "DIRECT_MANUFACTURER_TO_PHARMACY":
                    last_ship_ref, cur_t = add_hop(
                        pkg_ref, mfg_ref, gov_ref, cur_t, float(rng.uniform(6, 36)),
                        alloc_scope="GOVERNMENT_ONLY",
                    )
                elif route_choice == "DIRECT_DISTRIBUTOR_TO_PHARMACY":
                    _, cur_t = add_hop(
                        pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 28)),
                        alloc_scope="GOVERNMENT_ONLY",
                    )
                    last_ship_ref, cur_t = add_hop(
                        pkg_ref, dist_ref, gov_ref, cur_t + timedelta(hours=3),
                        float(rng.uniform(8, 40)), alloc_scope="GOVERNMENT_ONLY",
                    )
                else:
                    _, cur_t = add_hop(
                        pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 28)),
                        alloc_scope="GOVERNMENT_ONLY",
                    )
                    _, cur_t = add_hop(
                        pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=4),
                        float(rng.uniform(8, 36)), alloc_scope="GOVERNMENT_ONLY",
                    )
                    last_ship_ref, cur_t = add_hop(
                        pkg_ref, whol_ref, gov_ref, cur_t + timedelta(hours=4),
                        float(rng.uniform(6, 30)), alloc_scope="GOVERNMENT_ONLY",
                    )
                custodian = gov_ref
            else:
                _, cur_t = add_hop(pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 32)))
                _, cur_t = add_hop(
                    pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=4), float(rng.uniform(8, 42))
                )
                # 12% of normal commercial packages pass through a second authorized regional wholesaler (acyclic)
                last_whol = whol_ref
                if rng.random() < 0.12 and len(normal_whols) >= 2:
                    idx_w1 = [w.organization_ref for w in normal_whols].index(whol_ref)
                    if idx_w1 + 1 < len(normal_whols):
                        whol2_ref = normal_whols[idx_w1 + 1].organization_ref
                        _, cur_t = add_hop(
                            pkg_ref, whol_ref, whol2_ref, cur_t + timedelta(hours=3), float(rng.uniform(5, 24))
                        )
                        last_whol = whol2_ref
                # Rare benign handling damage (0.8%) to avoid trivial rule separability
                if rng.random() < 0.008:
                    last_ship_ref, cur_t = add_hop(
                        pkg_ref, last_whol, priv_ref, cur_t + timedelta(hours=4),
                        float(rng.uniform(5, 28)),
                        ship_status="reconciliation_required",
                        disposition="damaged",
                        receive_event_type="RECEIVING_DAMAGED",
                    )
                    pkg_status = "quarantined"
                else:
                    last_ship_ref, cur_t = add_hop(
                        pkg_ref, last_whol, priv_ref, cur_t + timedelta(hours=4),
                        float(rng.uniform(5, 28)),
                    )
                    pkg_status = str(rng.choice(["accepted", "dispensed"], p=[0.65, 0.35]))
                custodian = priv_ref

            verify_count = int(rng.choice([0, 1, 2, 3], p=[0.56, 0.30, 0.10, 0.04]))

        elif scenario == "B_DUPLICATE_VERIFICATION":
            _, cur_t = add_hop(pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 28)))
            _, cur_t = add_hop(pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=3), float(rng.uniform(6, 32)))
            last_ship_ref, cur_t = add_hop(pkg_ref, whol_ref, priv_ref, cur_t + timedelta(hours=3), float(rng.uniform(4, 24)))
            custodian = priv_ref
            # Mix obvious high-frequency clones and moderate borderline bursts
            if rng.random() < 0.7:
                verify_count = int(rng.integers(7, 22))
            else:
                verify_count = int(rng.integers(4, 8))
            pkg_status = str(rng.choice(["accepted", "dispensed"], p=[0.75, 0.25]))

        elif scenario == "C_ABNORMAL_CUSTODY":
            subtype = int(rng.integers(0, 3))
            if subtype == 0:
                # Commercial direct skip Manufacturer -> Pharmacy
                last_ship_ref, cur_t = add_hop(
                    pkg_ref, mfg_ref, priv_ref, cur_t, float(rng.uniform(6, 24))
                )
                custodian = priv_ref
            elif subtype == 1:
                # Reverse flow Pharmacy -> Wholesaler without REJECTED_HANDOVER
                _, cur_t = add_hop(pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(8, 28)))
                _, cur_t = add_hop(pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=2), float(rng.uniform(8, 28)))
                _, cur_t = add_hop(pkg_ref, whol_ref, priv_ref, cur_t + timedelta(hours=2), float(rng.uniform(6, 20)))
                last_ship_ref, cur_t = add_hop(
                    pkg_ref, priv_ref, whol_ref, cur_t + timedelta(hours=5), float(rng.uniform(4, 16))
                )
                custodian = whol_ref
            else:
                # Shadow insertion: pharmacy holds custody with zero upstream dispatch/receive
                custodian = priv_ref
            verify_count = int(rng.choice([0, 1, 2], p=[0.5, 0.35, 0.15]))

        elif scenario == "D_GOVERNMENT_DIVERSION":
            alloc_type = "GOVERNMENT"
            alloc_counter += 1
            gov_alloc_ref = f"ALLOC-{prefix}-{alloc_counter:05d}"
            gov_allocations.append(
                GovernmentAllocationInput(
                    allocation_ref=gov_alloc_ref,
                    batch_ref=b_ref,
                    intended_pharmacy_org_ref=gov_ref,
                    authorized_route_type="STANDARD_FOUR_TIER",
                    authorized_distributor_org_ref=dist_ref,
                    authorized_wholesaler_org_ref=whol_ref,
                    status="ACTIVE",
                )
            )
            _, cur_t = add_hop(
                pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 24)),
                alloc_scope="GOVERNMENT_ONLY",
            )
            _, cur_t = add_hop(
                pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=3), float(rng.uniform(6, 30)),
                alloc_scope="GOVERNMENT_ONLY",
            )
            # Diverted to a private commercial pharmacy instead of intended government facility
            last_ship_ref, cur_t = add_hop(
                pkg_ref, whol_ref, priv_ref, cur_t + timedelta(hours=3), float(rng.uniform(5, 24)),
                alloc_scope="MIXED",
            )
            custodian = priv_ref
            verify_count = int(rng.choice([0, 1, 2, 4], p=[0.4, 0.3, 0.2, 0.1]))

        elif scenario == "E_SHIPMENT_ANOMALY":
            _, cur_t = add_hop(pkg_ref, mfg_ref, shrink_dist.organization_ref, cur_t, float(rng.uniform(6, 24)))
            if shared_shrink_ship_ref is None or shared_shrink_count >= 4:
                shared_shrink_ship_ref = next_ship_ref()
                shared_shrink_count = 0
            shared_shrink_count += 1
            disp = str(rng.choice(["missing", "rejected"], p=[0.75, 0.25]))
            recv_evt = "RECEIVING_MISSING" if disp == "missing" else "RECEIVING_REJECTED"
            last_ship_ref, cur_t = add_hop(
                pkg_ref,
                shrink_dist.organization_ref,
                shrink_whol.organization_ref,
                cur_t + timedelta(hours=3),
                float(rng.uniform(10, 48)),
                ship_status="reconciliation_required",
                disposition=disp,
                receive_event_type=recv_evt,
            )
            pkg_status = disp
            custodian = shrink_whol.organization_ref
            verify_count = int(rng.choice([0, 1], p=[0.7, 0.3]))

        elif scenario == "F_SUSPICIOUS_CLUSTER":
            # Colluding wholesalers/pharmacies form horizontal/reciprocal loops + elevated edge discrepancies
            w1 = cluster_whols[0].organization_ref
            w2 = cluster_whols[-1].organization_ref
            p_bad = cluster_pharms[int(rng.integers(0, len(cluster_pharms)))].organization_ref

            _, cur_t = add_hop(pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 24)))
            _, cur_t = add_hop(pkg_ref, dist_ref, w1, cur_t + timedelta(hours=3), float(rng.uniform(6, 24)))
            # Some cluster packages follow a normal-looking 3-hop path via w1/w2 into p_bad,
            # while others create explicit w1 <-> w2 reciprocal loops.
            if w1 != w2 and rng.random() < 0.55:
                _, cur_t = add_hop(pkg_ref, w1, w2, cur_t + timedelta(hours=2), float(rng.uniform(5, 18)))
                if rng.random() < 0.45:
                    _, cur_t = add_hop(pkg_ref, w2, w1, cur_t + timedelta(hours=2), float(rng.uniform(5, 18)))
                    source_w = w1
                else:
                    source_w = w2
            else:
                source_w = w1 if rng.random() < 0.6 else w2

            # 45% of cluster packages exhibit missing/rejected on final hop; 55% look clean at package level!
            if rng.random() < 0.45:
                last_ship_ref, cur_t = add_hop(
                    pkg_ref, source_w, p_bad, cur_t + timedelta(hours=2),
                    float(rng.uniform(6, 22)),
                    ship_status="reconciliation_required",
                    disposition="missing",
                    receive_event_type="RECEIVING_MISSING",
                )
                pkg_status = "missing"
            else:
                last_ship_ref, cur_t = add_hop(
                    pkg_ref, source_w, p_bad, cur_t + timedelta(hours=2),
                    float(rng.uniform(6, 22)),
                )
                pkg_status = "accepted"
            custodian = p_bad
            verify_count = int(rng.choice([0, 1, 2], p=[0.5, 0.35, 0.15]))

        elif scenario == "G_ABNORMAL_TRANSIT":
            _, cur_t = add_hop(pkg_ref, mfg_ref, dist_ref, cur_t, float(rng.uniform(6, 24)))
            if rng.random() < 0.5:
                # Implausibly fast teleport-like cross-tier movement (< 0.12 hours)
                bad_hours = float(rng.uniform(0.01, 0.10))
            else:
                # Severely stalled/delayed transit (160 - 320 hours)
                bad_hours = float(rng.uniform(160.0, 320.0))
            _, cur_t = add_hop(pkg_ref, dist_ref, whol_ref, cur_t + timedelta(hours=1), bad_hours)
            last_ship_ref, cur_t = add_hop(
                pkg_ref, whol_ref, priv_ref, cur_t + timedelta(hours=2), float(rng.uniform(5, 24))
            )
            custodian = priv_ref
            verify_count = int(rng.choice([0, 1, 2], p=[0.6, 0.3, 0.1]))

        packages.append(
            PackageInput(
                package_ref=pkg_ref,
                batch_ref=b_ref,
                manufacturer_org_ref=mfg_ref,
                status=pkg_status,  # type: ignore[arg-type]
                custodian_org_ref=custodian,
                verify_count=verify_count,
                allocation_type=alloc_type,  # type: ignore[arg-type]
                government_allocation_ref=gov_alloc_ref,
                current_shipment_ref=last_ship_ref,
            )
        )

        labels.append(
            {
                "package_ref": pkg_ref,
                "split": split_name,
                "scenario_code": scenario,
                "scenario_name": spec.name,
                "is_anomaly": spec.is_anomaly,
            }
        )

    window_end = base_time + timedelta(days=35)
    request = AnalyzeRequest(
        contract_version="1.0",
        request_id=f"REQ-{prefix}-SYNTH-{seed}",
        generated_at=window_end,
        analysis_window=AnalysisWindow(start=base_time, end=window_end),
        snapshot=SupplyChainSnapshot(
            organizations=orgs,
            batches=batches,
            government_allocations=gov_allocations,
            packages=packages,
            shipments=shipments,
            shipment_packages=shipment_packages,
            events=events,
        ),
    )
    labels_df = pd.DataFrame(labels)
    return request, labels_df


def generate_all_datasets(
    output_dir: Path,
    sample_dir: Path,
    train_packages: int = 4000,
    val_packages: int = 1500,
    test_packages: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate and persist train/val/test datasets plus a small API sample payload."""
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_dir.mkdir(parents=True, exist_ok=True)

    splits = [
        ("train", train_packages, seed, datetime(2026, 8, 1, tzinfo=timezone.utc)),
        ("val", val_packages, seed + 1000, datetime(2026, 9, 10, tzinfo=timezone.utc)),
        ("test", test_packages, seed + 2000, datetime(2026, 10, 20, tzinfo=timezone.utc)),
    ]

    summary: dict[str, Any] = {"seed": seed, "splits": {}}
    for split_name, count, split_seed, base_dt in splits:
        req, df_labels = generate_split_snapshot(split_name, count, split_seed, base_dt)
        snap_path = output_dir / f"{split_name}_snapshot.json"
        lbl_path = output_dir / f"{split_name}_labels.csv"

        snap_path.write_text(req.model_dump_json(indent=2), encoding="utf-8")
        df_labels.to_csv(lbl_path, index=False)

        summary["splits"][split_name] = {
            "seed": split_seed,
            "packages": int(len(df_labels)),
            "anomalies": int(df_labels["is_anomaly"].sum()),
            "anomaly_rate": round(float(df_labels["is_anomaly"].mean()), 4),
            "scenario_counts": {k: int(v) for k, v in df_labels["scenario_code"].value_counts().to_dict().items()},
            "events": int(len(req.snapshot.events)),
            "shipments": int(len(req.snapshot.shipments)),
            "organizations": int(len(req.snapshot.organizations)),
        }

    # Generate small reproducible sample snapshot for smoke tests & docs
    sample_req, sample_labels = generate_split_snapshot(
        "sample", 80, seed + 5000, datetime(2026, 11, 1, tzinfo=timezone.utc)
    )
    (sample_dir / "sample_snapshot.json").write_text(sample_req.model_dump_json(indent=2), encoding="utf-8")
    sample_labels.to_csv(sample_dir / "sample_labels.csv", index=False)
    summary["sample"] = {
        "packages": int(len(sample_labels)),
        "anomalies": int(sample_labels["is_anomaly"].sum()),
    }

    (output_dir / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate PharmaTrace synthetic datasets.")
    parser.add_argument("--train-packages", type=int, default=4000)
    parser.add_argument("--val-packages", type=int, default=1500)
    parser.add_argument("--test-packages", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    ai_root = Path(__file__).resolve().parents[2]
    res = generate_all_datasets(
        output_dir=ai_root / "data" / "generated",
        sample_dir=ai_root / "data" / "sample",
        train_packages=args.train_packages,
        val_packages=args.val_packages,
        test_packages=args.test_packages,
        seed=args.seed,
    )
    print(json.dumps(res, indent=2))
