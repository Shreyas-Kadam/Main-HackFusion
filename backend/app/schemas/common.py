"""Shared Pydantic schemas used across the HackFusion API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class CursorPage(BaseModel, Generic[T]):
    """Cursor-paginated list response envelope."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    next_cursor: str | None = None
    has_more: bool = False


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    success: bool = False
    data: None = None
    error: dict[str, str]
    meta: dict[str, str]


class SuccessResponse(BaseModel, Generic[T]):
    """Standard success envelope."""

    success: bool = True
    data: T
    error: None = None
    meta: dict[str, str]


class RequestMeta(BaseModel):
    """Request metadata echoed in every response envelope."""

    request_id: str
    timestamp: datetime


class HealthCheck(BaseModel):
    status: str
    service: str = "hackfusion-backend"


def envelope(data: Any = None, *, error: dict | None = None, request_id: str = "") -> dict:
    """Build the standard API response envelope."""
    from datetime import datetime, timezone

    return {
        "success": error is None,
        "data": data,
        "error": error,
        "meta": {
            "request_id": request_id or f"req_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    }
