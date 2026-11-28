"""FastAPI v1 endpoints for PharmaTrace AI Microservice."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import settings
from app.core.security import verify_service_token
from app.models.loader import registry
from app.schemas.scoring import (
    BatchScoreRequest,
    BatchScoreResponse,
    PackageScoreRequest,
    ScoreResponse,
)
from app.services.scoring import score_package

router = APIRouter(prefix="/api/v1", tags=["ai-scoring"])


@router.get("/health")
def health_check() -> dict:
    return {
        "status": "ok" if registry.is_ready else "degraded",
        "service": settings.SERVICE_NAME,
        "version": settings.SERVICE_VERSION,
        "model_loaded": registry.is_ready,
    }


@router.get("/model-info", dependencies=[Depends(verify_service_token)])
def model_info() -> dict:
    if not registry.is_ready or registry.graph_bundle is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model artifacts are not loaded.",
        )
    bundle = registry.graph_bundle
    return {
        "model_name": bundle.get("model_name"),
        "model_version": bundle.get("model_version"),
        "feature_count": len(bundle.get("feature_columns", [])),
        "feature_columns": bundle.get("feature_columns", []),
        "top_features": dict(list(bundle.get("feature_importances", {}).items())[:8]),
        "experiment_comparison": (
            {
                k: {
                    "model_name": v.get("model_name"),
                    "test_metrics": v.get("test_metrics"),
                }
                for k, v in registry.experiment_results.get("models", {}).items()
            }
            if registry.experiment_results
            else None
        ),
    }


@router.post("/score", response_model=ScoreResponse, dependencies=[Depends(verify_service_token)])
def score_single(payload: PackageScoreRequest) -> ScoreResponse:
    if not registry.is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model artifacts are not loaded.",
        )
    return score_package(payload)


@router.post("/score/batch", response_model=BatchScoreResponse, dependencies=[Depends(verify_service_token)])
def score_batch(payload: BatchScoreRequest) -> BatchScoreResponse:
    if not registry.is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model artifacts are not loaded.",
        )
    results = [score_package(item) for item in payload.items]
    return BatchScoreResponse(count=len(results), results=results)
