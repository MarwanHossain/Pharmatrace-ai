"""Scenario specifications and metadata for controlled synthetic PharmaTrace data."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioSpec:
    """Metadata describing a synthetic supply-chain scenario."""

    code: str
    name: str
    is_anomaly: int
    description: str
    default_weight: float


SCENARIO_SPECS: dict[str, ScenarioSpec] = {
    "A_NORMAL": ScenarioSpec(
        code="A_NORMAL",
        name="Normal Supply Chain",
        is_anomaly=0,
        description="Legitimate Manufacturer -> Distributor -> Wholesaler -> Pharmacy and authorized Government allocation flows with realistic noise.",
        default_weight=0.80,
    ),
    "B_DUPLICATE_VERIFICATION": ScenarioSpec(
        code="B_DUPLICATE_VERIFICATION",
        name="Suspicious Duplicate Verification",
        is_anomaly=1,
        description="Abnormal public verification counts and tight verification bursts suggestive of cloned QR/serial usage.",
        default_weight=0.04,
    ),
    "C_ABNORMAL_CUSTODY": ScenarioSpec(
        code="C_ABNORMAL_CUSTODY",
        name="Abnormal Custody Relationship",
        is_anomaly=1,
        description="Unexpected tier transitions, reverse custody movements, or missing upstream custody chain.",
        default_weight=0.035,
    ),
    "D_GOVERNMENT_DIVERSION": ScenarioSpec(
        code="D_GOVERNMENT_DIVERSION",
        name="Government Medicine Diversion",
        is_anomaly=1,
        description="Government-allocated packages entering private commercial pharmacies or off-route custodians.",
        default_weight=0.035,
    ),
    "E_SHIPMENT_ANOMALY": ScenarioSpec(
        code="E_SHIPMENT_ANOMALY",
        name="Shipment Quantity & Outcome Anomaly",
        is_anomaly=1,
        description="Missing/rejected/damaged shipment dispositions and concentrated shrinkage corridors.",
        default_weight=0.03,
    ),
    "F_SUSPICIOUS_CLUSTER": ScenarioSpec(
        code="F_SUSPICIOUS_CLUSTER",
        name="Suspicious Organization Cluster",
        is_anomaly=1,
        description="Coordinated cluster of colluding intermediaries exhibiting reciprocal transfers and elevated neighborhood discrepancies.",
        default_weight=0.035,
    ),
    "G_ABNORMAL_TRANSIT": ScenarioSpec(
        code="G_ABNORMAL_TRANSIT",
        name="Abnormal Transit Behavior",
        is_anomaly=1,
        description="Implausibly rapid or severely delayed multi-tier transit durations inconsistent with normal logistics.",
        default_weight=0.025,
    ),
}
