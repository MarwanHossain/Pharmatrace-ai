"""Consistent error response schemas."""

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Machine-readable error code and safe human message."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Standard API error envelope."""

    status: str = "error"
    request_id: str
    error: ErrorDetail
