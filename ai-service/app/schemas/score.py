"""Request and response schemas compatible with Express ai.service.js (/api/v1/score)."""

from typing import Any
from pydantic import BaseModel, Field

from app.schemas.response import SeverityLevel


class CompatEventInput(BaseModel):
    """Event item mapped from Express investigator.service.js."""

    id: str | int | None = None
    serial: str | None = None
    event_type: str
    actor_org_id: str | None = None
    target_org_id: str | None = None
    shipment_ref: str | None = None
    created_at: str | None = None
    event_payload: dict[str, Any] = Field(default_factory=dict)


class CompatOrgInput(BaseModel):
    """Organization item mapped from Express investigator.service.js."""

    id: str
    name: str | None = None
    org_type: str = "unknown"
    pharmacy_classification: str | None = None
    license_active: bool = True


class CompatScoreRequest(BaseModel):
    """Single-package scoring request sent by Express scorePackageWithAi()."""

    entity_type: str = "package"
    entity_id: str | None = None
    serial: str = Field(..., min_length=1, max_length=128)
    allocation_type: str = "COMMERCIAL"
    status: str = "available"
    verify_count: int = Field(default=0, ge=0)
    expected_qty: int = Field(default=1, ge=0)
    received_qty: int = Field(default=1, ge=0)
    days_to_expiry: int = 365
    custodian_org_id: str | None = None
    events: list[CompatEventInput] = Field(default_factory=list)
    organizations: list[CompatOrgInput] = Field(default_factory=list)


class CompatBatchScoreRequest(BaseModel):
    """Batch scoring request sent by Express scoreBatchWithAi()."""

    items: list[CompatScoreRequest] = Field(default_factory=list, max_length=500)


class CompatScoreResponse(BaseModel):
    """Single-package scoring response consumed by Express investigator.service.js."""

    serial: str
    entity_type: str = "package"
    entity_id: str | None = None
    risk_score: int = Field(..., ge=0, le=100)
    raw_probability: float = Field(..., ge=0.0, le=1.0)
    baseline_risk_score: int = Field(..., ge=0, le=100)
    risk_level: SeverityLevel
    is_anomalous_pattern: bool
    model_name: str
    model_version: str
    signals: list[str] = Field(default_factory=list)
    feature_summary: dict[str, float] = Field(default_factory=dict)
    decision_support_notice: str


class CompatBatchScoreResponse(BaseModel):
    """Batch scoring response consumed by Express scoreBatchWithAi()."""

    count: int
    results: list[CompatScoreResponse] = Field(default_factory=list)


class CompatHealthResponse(BaseModel):
    """Health response consumed by Express checkAiHealth()."""

    status: str = "ok"
    service: str = "pharmatrace-ai-service"
    version: str = "1.0.0"
    model_loaded: bool
