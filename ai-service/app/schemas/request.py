"""Request schemas for the PharmaTrace AI inference API (contract v1.0)."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


OrganizationType = Literal["manufacturer", "distributor", "wholesaler", "pharmacy"]
PharmacyClassification = Literal["NOT_APPLICABLE", "PRIVATE_COMMERCIAL", "GOVERNMENT"]
OrganizationStatus = Literal["active", "suspended", "decommissioned"]
PackageStatus = Literal[
    "available",
    "in_transit",
    "accepted",
    "quarantined",
    "dispensed",
    "rejected",
    "missing",
]
AllocationType = Literal["COMMERCIAL", "GOVERNMENT"]
ShipmentStatus = Literal[
    "draft",
    "preparing",
    "pending",
    "in_transit",
    "partially_received",
    "accepted",
    "reconciliation_required",
    "closed",
]
DispositionStatus = Literal["outstanding", "accepted", "damaged", "missing", "rejected"]


class AnalysisWindow(BaseModel):
    """Time window bounding the extracted MariaDB snapshot."""

    start: datetime
    end: datetime


class OrganizationInput(BaseModel):
    """Minimal non-sensitive organization record mapped from MariaDB organizations."""

    organization_ref: str = Field(..., min_length=1, max_length=64)
    organization_type: str = Field(..., min_length=1, max_length=32)
    pharmacy_classification: str | None = None
    status: OrganizationStatus = "active"

    @field_validator("organization_type")
    @classmethod
    def normalize_org_type(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"manufacturer", "distributor", "wholesaler", "pharmacy"}
        if normalized not in allowed:
            raise ValueError(f"Unsupported organization_type '{value}'. Expected one of {sorted(allowed)}.")
        return normalized

    @field_validator("pharmacy_classification")
    @classmethod
    def normalize_pharmacy_classification(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        allowed = {"NOT_APPLICABLE", "PRIVATE_COMMERCIAL", "GOVERNMENT"}
        if normalized not in allowed:
            raise ValueError(
                f"Unsupported pharmacy_classification '{value}'. Expected one of {sorted(allowed)}."
            )
        return normalized


class BatchInput(BaseModel):
    """Optional batch metadata mapped from MariaDB batches."""

    batch_ref: str = Field(..., min_length=1, max_length=64)
    product_ref: str | None = Field(default=None, max_length=64)
    manufacturer_org_ref: str | None = Field(default=None, max_length=64)
    release_status: str | None = None
    quantity: int | None = Field(default=None, ge=0)


class GovernmentAllocationInput(BaseModel):
    """Optional government allocation record mapped from MariaDB government_allocations."""

    allocation_ref: str = Field(..., min_length=1, max_length=64)
    batch_ref: str = Field(..., min_length=1, max_length=64)
    intended_pharmacy_org_ref: str = Field(..., min_length=1, max_length=64)
    authorized_route_type: str = "STANDARD_FOUR_TIER"
    authorized_distributor_org_ref: str | None = None
    authorized_wholesaler_org_ref: str | None = None
    status: str = "ACTIVE"


class PackageInput(BaseModel):
    """Minimal serialized package state mapped from MariaDB packages."""

    package_ref: str = Field(..., min_length=1, max_length=128)
    batch_ref: str = Field(..., min_length=1, max_length=64)
    manufacturer_org_ref: str | None = Field(default=None, max_length=64)
    status: PackageStatus = "available"
    custodian_org_ref: str = Field(..., min_length=1, max_length=64)
    verify_count: int = Field(default=0, ge=0)
    allocation_type: AllocationType = "COMMERCIAL"
    government_allocation_ref: str | None = Field(default=None, max_length=64)
    current_shipment_ref: str | None = Field(default=None, max_length=64)
    seizure_status: str | None = None

    @field_validator("allocation_type", mode="before")
    @classmethod
    def normalize_allocation_type(cls, value: Any) -> str:
        if value is None:
            return "COMMERCIAL"
        normalized = str(value).strip().upper()
        if normalized not in {"COMMERCIAL", "GOVERNMENT"}:
            raise ValueError(f"Unsupported allocation_type '{value}'. Expected COMMERCIAL or GOVERNMENT.")
        return normalized


class ShipmentInput(BaseModel):
    """Minimal inter-organization shipment record mapped from MariaDB shipments."""

    shipment_ref: str = Field(..., min_length=1, max_length=64)
    from_org_ref: str = Field(..., min_length=1, max_length=64)
    to_org_ref: str = Field(..., min_length=1, max_length=64)
    status: ShipmentStatus = "in_transit"
    allocation_scope: str | None = None
    package_count: int | None = Field(default=None, ge=0)
    dispatched_at: datetime | None = None
    received_at: datetime | None = None


class ShipmentPackageInput(BaseModel):
    """Optional shipment line-item disposition mapped from MariaDB shipment_packages."""

    shipment_ref: str = Field(..., min_length=1, max_length=64)
    package_ref: str = Field(..., min_length=1, max_length=128)
    disposition_status: DispositionStatus = "outstanding"
    scanned_at_receiving: bool = False


class TraceabilityEventInput(BaseModel):
    """Traceability event mapped from MariaDB traceability_events."""

    event_ref: str = Field(..., min_length=1, max_length=64)
    event_type: str = Field(..., min_length=1, max_length=64)
    package_ref: str = Field(..., min_length=1, max_length=128)
    shipment_ref: str | None = Field(default=None, max_length=64)
    actor_org_ref: str = Field(..., min_length=1, max_length=64)
    target_org_ref: str | None = Field(default=None, max_length=64)
    occurred_at: datetime
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_type")
    @classmethod
    def normalize_event_type(cls, value: str) -> str:
        return value.strip().upper()


class SupplyChainSnapshot(BaseModel):
    """Normalized supply-chain snapshot assembled by Express."""

    organizations: list[OrganizationInput] = Field(default_factory=list, max_length=5000)
    batches: list[BatchInput] = Field(default_factory=list, max_length=10000)
    government_allocations: list[GovernmentAllocationInput] = Field(default_factory=list, max_length=5000)
    packages: list[PackageInput] = Field(default_factory=list, max_length=20000)
    shipments: list[ShipmentInput] = Field(default_factory=list, max_length=30000)
    shipment_packages: list[ShipmentPackageInput] = Field(default_factory=list, max_length=50000)
    events: list[TraceabilityEventInput] = Field(default_factory=list, max_length=100000)


class AnalyzeRequest(BaseModel):
    """Top-level POST /v1/analyze payload."""

    contract_version: str = Field(..., min_length=1, max_length=16)
    request_id: str = Field(..., min_length=1, max_length=128)
    generated_at: datetime
    analysis_window: AnalysisWindow
    snapshot: SupplyChainSnapshot
