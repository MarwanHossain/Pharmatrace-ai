"""Synthetic pharmaceutical supply-chain dataset generator.

Generates realistic organizations, products, batches, serialized packages,
shipments, and traceability events with normal and anomalous patterns,
using fixed random seeds for reproducibility and stratified train/val/test splits.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


ANOMALY_TYPES = (
    "NORMAL",
    "CLONED_QR_SUSPECT",
    "DUPLICATE_SCAN_ANOMALY",
    "SHIPMENT_QUANTITY_DISCREPANCY",
    "SHADOW_DIVERSION_RISK",
    "BROKEN_CUSTODY_HISTORY",
    "GOVERNMENT_DIVERSION_INDICATOR",
    "UNAUTHORIZED_CUSTODY_ACTIVITY",
)


@dataclass(frozen=True)
class Organization:
    id: str
    name: str
    org_type: str  # manufacturer, distributor, wholesaler, pharmacy, govt_hospital
    region: str
    tier: int
    license_active: bool = True


def _build_organizations() -> list[Organization]:
    orgs = [
        Organization("ORG-MFG-01", "Beximco Pharma Plant A", "manufacturer", "Dhaka", 1),
        Organization("ORG-MFG-02", "Square Pharma Unit II", "manufacturer", "Gazipur", 1),
        Organization("ORG-MFG-03", "Incepta Savar Facility", "manufacturer", "Dhaka", 1),
        Organization("ORG-DST-01", "Central Med Logistics", "distributor", "Dhaka", 2),
        Organization("ORG-DST-02", "Chattogram ColdChain", "distributor", "Chattogram", 2),
        Organization("ORG-DST-03", "Rajshahi Regional Dist", "distributor", "Rajshahi", 2),
        Organization("ORG-DST-04", "Sylhet Depot Hub", "distributor", "Sylhet", 2),
        Organization("ORG-WHL-01", "Dhaka Metro Wholesale", "wholesaler", "Dhaka", 3),
        Organization("ORG-WHL-02", "Khulna Pharma Wholesale", "wholesaler", "Khulna", 3),
        Organization("ORG-WHL-03", "Chattogram Trade House", "wholesaler", "Chattogram", 3),
        Organization("ORG-WHL-04", "Bogura Med Wholesale", "wholesaler", "Bogura", 3),
        Organization("ORG-PHM-01", "Lazz Pharma Dhanmondi", "pharmacy", "Dhaka", 4),
        Organization("ORG-PHM-02", "Tamanna Pharmacy Gulshan", "pharmacy", "Dhaka", 4),
        Organization("ORG-PHM-03", "Arogga Care Chattogram", "pharmacy", "Chattogram", 4),
        Organization("ORG-PHM-04", "Green Life Pharmacy", "pharmacy", "Rajshahi", 4),
        Organization("ORG-PHM-05", "Padma Medico Khulna", "pharmacy", "Khulna", 4),
        Organization("ORG-PHM-06", "Surma Pharmacy Sylhet", "pharmacy", "Sylhet", 4),
        Organization("ORG-GOV-01", "Dhaka Medical Govt Store", "govt_hospital", "Dhaka", 4),
        Organization("ORG-GOV-02", "Chattogram Govt Depot", "govt_hospital", "Chattogram", 4),
        # Unlicensed / rogue actor used in unauthorized custody anomalies
        Organization("ORG-ROGUE-01", "Unverified Transit Broker", "wholesaler", "Narayanganj", 3, license_active=False),
    ]
    return orgs


def generate_synthetic_dataset(
    n_packages: int = 2400,
    anomaly_rate: float = 0.16,
    seed: int = 42,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a reproducible synthetic pharmaceutical supply-chain dataset.

    Returns a dictionary containing DataFrames/records and split metadata.
    """
    rng = np.random.default_rng(seed)
    orgs = _build_organizations()
    org_by_type: dict[str, list[Organization]] = {}
    for o in orgs:
        if o.license_active:
            org_by_type.setdefault(o.org_type, []).append(o)
    rogue_org = next(o for o in orgs if not o.license_active)

    products = [
        {"id": "PROD-01", "name": "Napa Extend 665mg", "gtin": "08941100001012"},
        {"id": "PROD-02", "name": "Seclo 20mg Capsule", "gtin": "08941100002026"},
        {"id": "PROD-03", "name": "Monas 10mg Tablet", "gtin": "08941100003030"},
        {"id": "PROD-04", "name": "Azithrocin 500mg", "gtin": "08941100004044"},
        {"id": "PROD-05", "name": "Maxpro 20mg MUPS", "gtin": "08941100005058"},
    ]

    base_time = datetime(2026, 9, 1, 8, 0, 0, tzinfo=timezone.utc)
    n_batches = max(24, n_packages // 50)
    batches: list[dict[str, Any]] = []
    for b_idx in range(n_batches):
        mfg = org_by_type["manufacturer"][b_idx % len(org_by_type["manufacturer"])]
        prod = products[b_idx % len(products)]
        mfd = base_time - timedelta(days=int(rng.integers(15, 90)))
        exp = mfd + timedelta(days=int(rng.integers(365, 730)))
        batches.append(
            {
                "id": f"BATCH-{b_idx + 1:04d}",
                "batch_no": f"BN-2026-{b_idx + 1:04d}",
                "product_id": prod["id"],
                "product_name": prod["name"],
                "manufacturer_id": mfg.id,
                "mfd": mfd.strftime("%Y-%m-%d"),
                "exp": exp.strftime("%Y-%m-%d"),
                "days_to_expiry": int((exp - base_time).days),
            }
        )

    n_anomalies = int(round(n_packages * anomaly_rate))
    n_normal = n_packages - n_anomalies
    anomaly_choices = list(ANOMALY_TYPES[1:])
    labels_list = ["NORMAL"] * n_normal + [
        anomaly_choices[i % len(anomaly_choices)] for i in range(n_anomalies)
    ]
    perm = rng.permutation(n_packages)
    labels_list = [labels_list[i] for i in perm]

    packages: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    shipments: list[dict[str, Any]] = []
    event_counter = 1
    shipment_counter = 1

    for idx in range(n_packages):
        label = labels_list[idx]
        is_anomaly = int(label != "NORMAL")
        batch = batches[idx % len(batches)]
        mfg_id = batch["manufacturer_id"]
        dst = org_by_type["distributor"][int(rng.integers(0, len(org_by_type["distributor"])))]
        whl = org_by_type["wholesaler"][int(rng.integers(0, len(org_by_type["wholesaler"])))]
        phm = org_by_type["pharmacy"][int(rng.integers(0, len(org_by_type["pharmacy"])))]
        gov = org_by_type["govt_hospital"][int(rng.integers(0, len(org_by_type["govt_hospital"])))]

        serial = f"SN-PT-{idx + 1:06d}"
        is_govt_stock = label == "GOVERNMENT_DIVERSION_INDICATOR" or (
            label == "NORMAL" and rng.random() < 0.12
        )
        allocation_type = "GOVERNMENT" if is_govt_stock else "COMMERCIAL"
        t0 = base_time + timedelta(hours=int(rng.integers(0, 720)))

        # Default normal chain: MFG -> DST -> WHL -> (GOV if govt else PHM)
        final_dest = gov if is_govt_stock else phm
        verify_count = int(rng.choice([0, 1], p=[0.35, 0.65]))
        qty_expected = int(rng.integers(20, 100))
        qty_received = qty_expected
        pkg_status = "verified" if verify_count == 1 else "in_custody"
        custodian_id = final_dest.id

        pkg_events: list[dict[str, Any]] = []

        def add_evt(
            evt_type: str,
            actor_id: str,
            target_id: str | None,
            ts: datetime,
            shp_ref: str | None = None,
            payload: dict[str, Any] | None = None,
        ) -> None:
            nonlocal event_counter
            pkg_events.append(
                {
                    "id": f"EVT-{event_counter:07d}",
                    "serial": serial,
                    "event_type": evt_type,
                    "actor_org_id": actor_id,
                    "target_org_id": target_id,
                    "shipment_ref": shp_ref,
                    "created_at": ts.isoformat(),
                    "event_payload": payload or {},
                }
            )
            event_counter += 1

        def add_ship(
            sender_id: str,
            receiver_id: str,
            ts: datetime,
            expected: int,
            received: int,
        ) -> str:
            nonlocal shipment_counter
            ref = f"SHP-{shipment_counter:06d}"
            shipment_counter += 1
            shipments.append(
                {
                    "shipment_ref": ref,
                    "sender_org_id": sender_id,
                    "receiver_org_id": receiver_id,
                    "expected_qty": expected,
                    "received_qty": received,
                    "created_at": ts.isoformat(),
                }
            )
            return ref

        # 1. Commissioned at Manufacturer
        add_evt("COMMISSIONED", mfg_id, mfg_id, t0)

        if label == "NORMAL":
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            add_evt("RECEIVED", dst.id, dst.id, t0 + timedelta(hours=18), s1)

            s2 = add_ship(dst.id, whl.id, t0 + timedelta(hours=26), qty_expected, qty_expected)
            add_evt("SHIPPED", dst.id, whl.id, t0 + timedelta(hours=26), s2)
            add_evt("RECEIVED", whl.id, whl.id, t0 + timedelta(hours=42), s2)

            s3 = add_ship(whl.id, final_dest.id, t0 + timedelta(hours=50), qty_expected, qty_expected)
            add_evt("SHIPPED", whl.id, final_dest.id, t0 + timedelta(hours=50), s3)
            add_evt("RECEIVED", final_dest.id, final_dest.id, t0 + timedelta(hours=62), s3)
            if verify_count == 1:
                add_evt("PUBLIC_VERIFIED", final_dest.id, None, t0 + timedelta(hours=80))

        elif label == "CLONED_QR_SUSPECT":
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            add_evt("RECEIVED", dst.id, dst.id, t0 + timedelta(hours=18), s1)
            s2 = add_ship(dst.id, phm.id, t0 + timedelta(hours=28), qty_expected, qty_expected)
            add_evt("SHIPPED", dst.id, phm.id, t0 + timedelta(hours=28), s2)
            add_evt("RECEIVED", phm.id, phm.id, t0 + timedelta(hours=40), s2)
            verify_count = int(rng.integers(5, 18))
            pkg_status = "quarantined"
            for v in range(verify_count):
                add_evt(
                    "PUBLIC_VERIFIED",
                    phm.id,
                    None,
                    t0 + timedelta(hours=42 + v * 0.5),
                    payload={"scan_region": "multi_region" if v % 2 == 0 else phm.region},
                )

        elif label == "DUPLICATE_SCAN_ANOMALY":
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            add_evt("RECEIVED", dst.id, dst.id, t0 + timedelta(hours=16), s1)
            s2 = add_ship(dst.id, whl.id, t0 + timedelta(hours=24), qty_expected, qty_expected)
            add_evt("SHIPPED", dst.id, whl.id, t0 + timedelta(hours=24), s2)
            add_evt("RECEIVED", whl.id, whl.id, t0 + timedelta(hours=36), s2)
            verify_count = int(rng.integers(3, 8))
            for v in range(verify_count):
                add_evt("PUBLIC_VERIFIED", whl.id, None, t0 + timedelta(hours=40 + v * 2))

        elif label == "SHIPMENT_QUANTITY_DISCREPANCY":
            shortfall = int(rng.integers(5, max(6, qty_expected // 2)))
            qty_received = qty_expected - shortfall
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_received)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            add_evt(
                "RECEIVED",
                dst.id,
                dst.id,
                t0 + timedelta(hours=20),
                s1,
                payload={"shortage": shortfall},
            )
            pkg_status = "missing" if rng.random() < 0.5 else "in_custody"
            custodian_id = dst.id

        elif label == "SHADOW_DIVERSION_RISK":
            # Normal verify_count (1) & normal qty, but skips distributor/wholesaler or loops back!
            s1 = add_ship(mfg_id, phm.id, t0 + timedelta(hours=5), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, phm.id, t0 + timedelta(hours=5), s1)
            add_evt("RECEIVED", phm.id, phm.id, t0 + timedelta(hours=14), s1)
            # Loop back to a different wholesaler (reverse tier flow)
            other_whl = org_by_type["wholesaler"][(org_by_type["wholesaler"].index(whl) + 1) % len(org_by_type["wholesaler"])]
            s2 = add_ship(phm.id, other_whl.id, t0 + timedelta(hours=20), qty_expected, qty_expected)
            add_evt("SHIPPED", phm.id, other_whl.id, t0 + timedelta(hours=20), s2)
            add_evt("RECEIVED", other_whl.id, other_whl.id, t0 + timedelta(hours=28), s2)
            verify_count = 1
            custodian_id = other_whl.id
            add_evt("PUBLIC_VERIFIED", other_whl.id, None, t0 + timedelta(hours=35))

        elif label == "BROKEN_CUSTODY_HISTORY":
            # Disconnected custody: MFG ships to DST, but later WHL->PHM happens without DST->WHL!
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            # Missing RECEIVED at dst and missing SHIPPED dst->whl
            s3 = add_ship(whl.id, phm.id, t0 + timedelta(hours=48), qty_expected, qty_expected)
            add_evt("SHIPPED", whl.id, phm.id, t0 + timedelta(hours=48), s3)
            add_evt("RECEIVED", phm.id, phm.id, t0 + timedelta(hours=60), s3)
            verify_count = 1
            add_evt("PUBLIC_VERIFIED", phm.id, None, t0 + timedelta(hours=72))

        elif label == "GOVERNMENT_DIVERSION_INDICATOR":
            # Government-allocated stock routed into a private commercial pharmacy!
            s1 = add_ship(mfg_id, dst.id, t0 + timedelta(hours=4), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, dst.id, t0 + timedelta(hours=4), s1)
            add_evt("RECEIVED", dst.id, dst.id, t0 + timedelta(hours=18), s1)
            s2 = add_ship(dst.id, gov.id, t0 + timedelta(hours=25), qty_expected, qty_expected)
            add_evt("SHIPPED", dst.id, gov.id, t0 + timedelta(hours=25), s2)
            add_evt("RECEIVED", gov.id, gov.id, t0 + timedelta(hours=36), s2)
            # Diverted from govt hospital to commercial pharmacy
            s3 = add_ship(gov.id, phm.id, t0 + timedelta(hours=45), qty_expected, qty_expected)
            add_evt("SHIPPED", gov.id, phm.id, t0 + timedelta(hours=45), s3)
            add_evt("RECEIVED", phm.id, phm.id, t0 + timedelta(hours=54), s3)
            verify_count = 1
            custodian_id = phm.id
            add_evt("PUBLIC_VERIFIED", phm.id, None, t0 + timedelta(hours=64))

        elif label == "UNAUTHORIZED_CUSTODY_ACTIVITY":
            # Passes through unlicensed rogue actor
            s1 = add_ship(mfg_id, rogue_org.id, t0 + timedelta(hours=6), qty_expected, qty_expected)
            add_evt("SHIPPED", mfg_id, rogue_org.id, t0 + timedelta(hours=6), s1)
            add_evt("RECEIVED", rogue_org.id, rogue_org.id, t0 + timedelta(hours=16), s1)
            s2 = add_ship(rogue_org.id, phm.id, t0 + timedelta(hours=22), qty_expected, qty_expected)
            add_evt("SHIPPED", rogue_org.id, phm.id, t0 + timedelta(hours=22), s2)
            add_evt("RECEIVED", phm.id, phm.id, t0 + timedelta(hours=32), s2)
            verify_count = 1
            custodian_id = phm.id
            add_evt("PUBLIC_VERIFIED", phm.id, None, t0 + timedelta(hours=40))

        events.extend(pkg_events)
        packages.append(
            {
                "serial": serial,
                "batch_id": batch["id"],
                "batch_no": batch["batch_no"],
                "product_id": batch["product_id"],
                "manufacturer_id": mfg_id,
                "custodian_org_id": custodian_id,
                "allocation_type": allocation_type,
                "status": pkg_status,
                "verify_count": verify_count,
                "expected_qty": qty_expected,
                "received_qty": qty_received,
                "days_to_expiry": batch["days_to_expiry"],
                "anomaly_type": label,
                "is_anomaly": is_anomaly,
            }
        )

    pkg_df = pd.DataFrame(packages)
    # Stratified train / val / test split (60 / 20 / 20)
    splits = np.empty(len(pkg_df), dtype=object)
    for atype, grp_idx in pkg_df.groupby("anomaly_type").groups.items():
        idx_arr = np.array(list(grp_idx))
        rng.shuffle(idx_arr)
        n_grp = len(idx_arr)
        n_train = int(round(0.6 * n_grp))
        n_val = int(round(0.2 * n_grp))
        splits[idx_arr[:n_train]] = "train"
        splits[idx_arr[n_train : n_train + n_val]] = "val"
        splits[idx_arr[n_train + n_val :]] = "test"
    pkg_df["split"] = splits

    result = {
        "organizations": [asdict(o) for o in orgs],
        "batches": batches,
        "packages": pkg_df,
        "shipments": pd.DataFrame(shipments),
        "events": pd.DataFrame(events),
        "metadata": {
            "seed": seed,
            "n_packages": len(pkg_df),
            "n_anomalies": int(pkg_df["is_anomaly"].sum()),
            "anomaly_rate": float(pkg_df["is_anomaly"].mean()),
            "split_counts": pkg_df["split"].value_counts().to_dict(),
            "anomaly_counts": pkg_df["anomaly_type"].value_counts().to_dict(),
        },
    }

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "organizations.json", "w", encoding="utf-8") as f:
            json.dump(result["organizations"], f, indent=2)
        with open(out / "batches.json", "w", encoding="utf-8") as f:
            json.dump(result["batches"], f, indent=2)
        pkg_df.to_csv(out / "packages.csv", index=False)
        result["shipments"].to_csv(out / "shipments.csv", index=False)
        result["events"].to_csv(out / "events.csv", index=False)
        with open(out / "dataset_metadata.json", "w", encoding="utf-8") as f:
            json.dump(result["metadata"], f, indent=2)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic PharmaTrace AI supply-chain data.")
    parser.add_argument("--n-packages", type=int, default=2400)
    parser.add_argument("--anomaly-rate", type=float, default=0.16)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=str, default="data/generated")
    args = parser.parse_args()

    res = generate_synthetic_dataset(
        n_packages=args.n_packages,
        anomaly_rate=args.anomaly_rate,
        seed=args.seed,
        output_dir=args.output_dir,
    )
    print(json.dumps(res["metadata"], indent=2))


if __name__ == "__main__":
    main()
