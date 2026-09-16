from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class TrashSessionStatusRequest(BaseModel):
    status: Literal["preparing", "ready", "recognizing", "uploading", "failed"]


class TrashSessionStatusResponse(BaseModel):
    success: Literal[True]
    session_id: UUID
    status: Literal["preparing", "ready", "recognizing", "uploading", "failed"]


class TrashRawDataRequest(BaseModel):
    raw_weight: float | None = Field(default=None, allow_inf_nan=False)
    image_url: str | None = None
    ai_raw_result: dict[str, Any] | None = None
    sensor_data: dict[str, Any] | None = None
