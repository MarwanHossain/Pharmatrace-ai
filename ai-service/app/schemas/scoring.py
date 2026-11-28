"""Pydantic request and response schemas for AI anomaly scoring."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class OrganizationContext(BaseModel):
    id: str
    name: str | None = None
    org_type: str = "unknown"
    tier: int | None = None
    license_active: bool = True
    region: str | None = ""


class TraceEventInput(BaseModel):
    id: str | int | None = None
    serial: str | None = None
    event_type: str
    actor_org_id: str | None = None
    target_org_id: str | None = None
    shipment_ref: str | None = None
    created_at: str | None = None
    event_payload: dict[str, Any] = Field(default_factory=dict)


class PackageScoreRequest(BaseModel):
    entity_type: str = Field(default="package", description="package | alert | case")
    entity_id: str | None = None
    serial: str
    allocation_type: str = "COMMERCIAL"
    status: str = "in_custody"
    verify_count: int = 0
    expected_qty: float = 0.0
    received_qty: float | None = None
    days_to_expiry: float = 365.0
    custodian_org_id: str | None = None
    events: list[TraceEventInput] = Field(default_factory=list)
    organizations: list[OrganizationContext] = Field(default_factory=list)


class BatchScoreRequest(BaseModel):
    items: list[PackageScoreRequest] = Field(min_length=1, max_length=100)


class SignalExplanation(BaseModel):
    code: str
    label: str
    severity: str
    feature_name: str
    feature_value: float
    description: str


class ScoreResponse(BaseModel):
    entity_type: str
    entity_id: str | None = None
    serial: str
    risk_score: int = Field(ge=0, le=100)
    raw_probability: float = Field(ge=0.0, le=1.0)
    baseline_risk_score: int = Field(ge=0, le=100)
    risk_level: str
    is_anomalous_pattern: bool
    model_name: str
    model_version: str
    signals: list[SignalExplanation] = Field(default_factory=list)
    feature_summary: dict[str, float] = Field(default_factory=dict)
    decision_support_notice: str = (
        "AI Decision Support only: probabilistic risk indicator intended to assist "
        "authorized investigators. Not a confirmed finding of fraud or regulatory action."
    )


class BatchScoreResponse(BaseModel):
    count: int
    results: list[ScoreResponse]
