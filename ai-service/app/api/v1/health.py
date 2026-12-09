"""Health and readiness probe endpoints."""

from datetime import datetime, timezone
from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.models.loader import model_registry
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.schemas.response import HealthResponse, ReadyResponse


router = APIRouter(tags=["probes"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Liveness check confirming the FastAPI process is running."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="pharmatrace-ai-service",
        contract_version=settings.contract_version,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ErrorResponse}},
)
def readiness_check(request: Request) -> ReadyResponse | JSONResponse:
    """Readiness check confirming trained model and preprocessing artifacts are loaded."""
    settings = get_settings()
    request_id = getattr(request.state, "request_id", "ready-check")

    if not model_registry.is_ready or model_registry.bundle is None:
        err = ErrorResponse(
            request_id=request_id,
            error=ErrorDetail(
                code="MODEL_NOT_READY",
                message="The inference model is not currently available.",
            ),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=err.model_dump(),
        )

    bundle = model_registry.bundle
    return ReadyResponse(
        status="ready",
        model_loaded=True,
        model_name=bundle.model_name,
        model_version=bundle.model_version,
        contract_version=settings.contract_version,
        timestamp=datetime.now(timezone.utc),
    )
