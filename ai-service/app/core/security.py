"""Server-to-server service token authentication for FastAPI endpoints.

Accepts either `Authorization: Bearer <token>` (Handover v1.0) or
`X-AI-Service-Token: <token>` (Express ai.service.js compatibility).
"""

import hmac
from fastapi import Header, HTTPException, Request, status
from app.core.config import get_settings


def verify_service_token(
    request: Request,
    authorization: str | None = Header(default=None),
    x_ai_service_token: str | None = Header(default=None, alias="X-AI-Service-Token"),
) -> str:
    """Validate the internal Express-to-FastAPI credential."""
    settings = get_settings()
    expected = (settings.ai_service_token or "").strip()
    request_id = getattr(request.state, "request_id", "unknown")

    if not expected or expected == "replace_with_local_secret":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "error",
                "request_id": request_id,
                "error": {
                    "code": "SERVICE_AUTH_NOT_CONFIGURED",
                    "message": "Service authentication is not configured.",
                },
            },
        )

    provided: str | None = None
    if x_ai_service_token:
        provided = x_ai_service_token.strip()
    elif authorization and authorization.startswith("Bearer "):
        provided = authorization.removeprefix("Bearer ").strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "status": "error",
                "request_id": request_id,
                "error": {
                    "code": "INVALID_OR_MISSING_TOKEN",
                    "message": "Missing or invalid service authentication token.",
                },
            },
        )

    return "authorized"
