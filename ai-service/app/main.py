"""FastAPI application entry point for the PharmaTrace AI microservice."""

from contextlib import asynccontextmanager
import uuid
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.compat_score import router as compat_router
from app.api.v1.health import router as health_router
from app.api.v1.inference import router as inference_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.models.loader import model_registry
from app.schemas.errors import ErrorDetail, ErrorResponse


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Load trained model artifacts once at startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    model_registry.load(settings.resolved_artifact_dir())
    yield

class RequestSizeLimitMiddleware:
    """Enforce request body size limits for all HTTP requests."""

    def __init__(self, app, max_request_bytes: int):
        self.app = app
        self.max_request_bytes = max_request_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = next(
            (
                value.decode("latin-1")
                for key, value in scope.get("headers", [])
                if key.lower() == b"x-request-id"
            ),
            None,
        ) or str(uuid.uuid4())

        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_request_id(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))

                if not any(
                    key.lower() == b"x-request-id"
                    for key, _ in headers
                ):
                    headers.append(
                        (b"x-request-id", request_id.encode("latin-1"))
                    )

                message = {**message, "headers": headers}

            await send(message)

        body_messages = []
        total_bytes = 0

        while True:
            message = await receive()

            if message["type"] == "http.disconnect":
                body_messages.append(message)
                break

            if message["type"] == "http.request":
                total_bytes += len(message.get("body", b""))

                if total_bytes > self.max_request_bytes:
                    error = ErrorResponse(
                        request_id=request_id,
                        error=ErrorDetail(
                            code="PAYLOAD_TOO_LARGE",
                            message="Request payload exceeds configured maximum size.",
                        ),
                    )

                    response = JSONResponse(
                        status_code=413,
                        content=error.model_dump(),
                    )
                    await response(scope, receive, send_with_request_id)
                    return

            body_messages.append(message)

            if message["type"] == "http.request" and not message.get(
                "more_body", False
            ):
                break

        async def replay_receive():
            if body_messages:
                return body_messages.pop(0)
            return await receive()

        await self.app(scope, replay_receive, send_with_request_id)
def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="PharmaTrace AI — Graph-Enhanced Anomaly Detection Service",
        description=(
            "Internal FastAPI microservice providing graph-enhanced anomaly scoring "
            "and explainable investigation indicators for the PharmaTrace AI platform."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
    RequestSizeLimitMiddleware,
    max_request_bytes=settings.max_request_bytes,
)

  

    @application.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        request_id = getattr(request.state, "request_id", "unknown")
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            return JSONResponse(status_code=exc.status_code, content=exc.detail)
        err = ErrorResponse(
            request_id=request_id,
            error=ErrorDetail(code="HTTP_ERROR", message=str(exc.detail)),
        )
        return JSONResponse(status_code=exc.status_code, content=err.model_dump())

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        request_id = getattr(request.state, "request_id", "unknown")
        first_err = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(x) for x in first_err.get("loc", []))
        msg = first_err.get("msg", "Request validation failed.")
        detail_msg = f"Validation failed at '{loc}': {msg}" if loc else msg
        err = ErrorResponse(
            request_id=request_id,
            error=ErrorDetail(code="VALIDATION_ERROR", message=detail_msg),
        )
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=err.model_dump())

    application.include_router(health_router)
    application.include_router(inference_router)
    application.include_router(compat_router)
    return application


app = create_app()
