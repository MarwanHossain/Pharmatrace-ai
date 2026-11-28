"""Service-to-service authentication for internal FastAPI endpoints."""

from __future__ import annotations

import hmac
from fastapi import Header, HTTPException, status

from app.core.config import settings


def verify_service_token(
    x_ai_service_token: str | None = Header(default=None, alias="X-AI-Service-Token"),
) -> str:
    """Validate the shared internal service token using constant-time comparison."""
    expected = settings.AI_SERVICE_TOKEN
    if not expected or not x_ai_service_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid AI service authentication token.",
        )
    if not hmac.compare_digest(x_ai_service_token.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid AI service authentication token.",
        )
    return x_ai_service_token
