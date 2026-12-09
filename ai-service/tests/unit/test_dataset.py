"""Unit tests for the reproducible synthetic PharmaTrace dataset generator."""

from datetime import datetime, timezone

from training.dataset.generator import generate_split_snapshot
from training.dataset.scenarios import SCENARIO_SPECS


def test_reproducible_generation_same_seed():
    base_dt = datetime(2026, 9, 1, tzinfo=timezone.utc)
    req1, df1 = generate_split_snapshot("unit", 120, seed=101, base_time=base_dt)
    req2, df2 = generate_split_snapshot("unit", 120, seed=101, base_time=base_dt)

    assert req1.model_dump() == req2.model_dump()
    assert df1.equals(df2)


def test_all_seven_scenarios_present_and_labeled():
    base_dt = datetime(2026, 9, 1, tzinfo=timezone.utc)
    req, df = generate_split_snapshot("unit", 400, seed=77, base_time=base_dt)

    assert len(req.snapshot.packages) == 400
    assert len(df) == 400
    present = set(df["scenario_code"].unique())
    assert present == set(SCENARIO_SPECS.keys())

    # Label correctness: A_NORMAL == 0, all others == 1
    assert (df.loc[df["scenario_code"] == "A_NORMAL", "is_anomaly"] == 0).all()
    assert (df.loc[df["scenario_code"] != "A_NORMAL", "is_anomaly"] == 1).all()


def test_disjoint_splits_have_no_package_or_org_overlap():
    req_a, _ = generate_split_snapshot("train", 100, seed=1, base_time=datetime(2026, 8, 1, tzinfo=timezone.utc))
    req_b, _ = generate_split_snapshot("val", 100, seed=2, base_time=datetime(2026, 9, 1, tzinfo=timezone.utc))

    pkgs_a = {p.package_ref for p in req_a.snapshot.packages}
    pkgs_b = {p.package_ref for p in req_b.snapshot.packages}
    assert pkgs_a.isdisjoint(pkgs_b)

    orgs_a = {o.organization_ref for o in req_a.snapshot.organizations}
    orgs_b = {o.organization_ref for o in req_b.snapshot.organizations}
    assert orgs_a.isdisjoint(orgs_b)
