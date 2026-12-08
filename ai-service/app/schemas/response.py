"""Response schemas for the PharmaTrace AI inference API (contract v1.0)."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


SeverityLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class ModelMetadata(BaseModel):
    """Metadata identifying the active inference model and artifact version."""

    name: str
    version: str
    approach: str


class AnalysisSummary(BaseModel):
    """Counts and timestamp summarizing an inference pass."""

    analyzed_entities: int = Field(..., ge=0)
    analyzed_events: int = Field(..., ge=0)
    anomalies_found: int = Field(..., ge=0)
    generated_at: datetime


class PredictionSubject(BaseModel):
    """Primary entity targeted by an anomaly prediction."""

    entity_type: Literal["package", "organization", "shipment"]
    entity_ref: str


class PredictionEvidence(BaseModel):
    """Input snapshot references supporting a prediction (never fabricated)."""

    package_refs: list[str] = Field(default_factory=list)
    organization_refs: list[str] = Field(default_factory=list)
    shipment_refs: list[str] = Field(default_factory=list)
    event_refs: list[str] = Field(default_factory=list)


class ContributingFeature(BaseModel):
    """Feature attribution explaining why an entity was scored as anomalous."""

    name: str
    contribution: float = Field(..., ge=0.0, le=1.0)
    description: str


class AnomalyPrediction(BaseModel):
    """Structured, explainable anomaly prediction returned to Express."""

    fingerprint: str
    anomaly_type: str
    suggested_alert_type: str
    subject: PredictionSubject
    anomaly_score: float = Field(..., ge=0.0, le=1.0)
    score_semantics: str = "normalized_anomaly_score_not_probability"
    severity: SeverityLevel
    title: str
    summary: str
    explanation: str
    evidence: PredictionEvidence
    contributing_features: list[ContributingFeature] = Field(default_factory=list)
    created_at: datetime


class AnalyzeResponse(BaseModel):
    """Top-level POST /v1/analyze response."""

    contract_version: str = "1.0"
    request_id: str
    status: Literal["success"] = "success"
    model: ModelMetadata
    analysis: AnalysisSummary
    predictions: list[AnomalyPrediction] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Response for GET /health."""

    status: Literal["ok"] = "ok"
    service: str = "pharmatrace-ai-service"
    contract_version: str = "1.0"
    timestamp: datetime


class ReadyResponse(BaseModel):
    """Response for GET /ready."""

    status: Literal["ready"] = "ready"
    model_loaded: bool = True
    model_name: str
    model_version: str
    contract_version: str = "1.0"
    timestamp: datetime
