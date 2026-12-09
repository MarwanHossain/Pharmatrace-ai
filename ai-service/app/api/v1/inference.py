"""Versioned inference endpoint for PharmaTrace AI anomaly detection."""

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.core.logging import logger
from app.core.security import verify_service_token
from app.models.loader import model_registry
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.schemas.request import AnalyzeRequest
from app.schemas.response import AnalyzeResponse
from app.services.anomaly_service import (
    AnomalyAnalysisService,
    ContractVersionConflictError,
    ModelNotReadyError,
)


router = APIRouter(prefix="/v1", tags=["inference"])


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def analyze_snapshot(
    payload: AnalyzeRequest,
    request: Request,
    _: str = Depends(verify_service_token),
) -> AnalyzeResponse | JSONResponse:
    """Analyze a normalized PharmaTrace supply-chain snapshot and return explainable predictions."""
    request.state.request_id = payload.request_id
    service = AnomalyAnalysisService(model_registry)

    try:
        return service.analyze(payload)
    except ContractVersionConflictError as exc:
        err = ErrorResponse(
            request_id=payload.request_id,
            error=ErrorDetail(code="UNSUPPORTED_CONTRACT_VERSION", message=str(exc)),
        )
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=err.model_dump())
    except ModelNotReadyError as exc:
        err = ErrorResponse(
            request_id=payload.request_id,
            error=ErrorDetail(code="MODEL_NOT_READY", message=str(exc)),
        )
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=err.model_dump())
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        logger.exception("Unexpected inference error for request_id=%s: %s", payload.request_id, type(exc).__name__)
        err = ErrorResponse(
            request_id=payload.request_id,
            error=ErrorDetail(
                code="INTERNAL_INFERENCE_ERROR",
                message="An unexpected error occurred during anomaly analysis.",
            ),
        )
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=err.model_dump())
