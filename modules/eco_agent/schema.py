from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from modules.eco_agent.auth import (
    AGENT_ACCESS_TOKEN_EXPIRE_SECONDS,
    AGENT_REFRESH_TOKEN_EXPIRE_DAYS,
    BINDING_CODE_TTL_SECONDS,
)


class BindingCodeRequest(BaseModel):
    device_uuid: UUID


class BindingCodeResponse(BaseModel):
    code: str
    device_secret: str
    expires_at: datetime


class BindRequest(BaseModel):
    code: str


class BindResponse(BaseModel):
    status: Literal["consumed"] = "consumed"


class BindingCodeTokenResponse(BaseModel):
    status: Literal["pending", "consumed"]
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    id_token: str | None = None


class AgentTokenRefreshRequest(BaseModel):
    refresh_token: str


class AgentTokenRefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class RevokeResponse(BaseModel):
    revoked: bool


class DeviceBindingSummary(BaseModel):
    id: UUID
    device_id: UUID
    status: str
    bound_at: datetime
    last_seen: datetime | None = None
    revoked_at: datetime | None = None


class DigitalUsageEvent(BaseModel):
    event_id: str
    path_type: Literal["computer", "drive", "printer"]
    usage_date: str
    collected_at: datetime
    # computer
    pc_active_hours: float | None = None
    pc_idle_hours: float | None = None
    pc_avg_cpu_util: float | None = None
    cpu_model: str | None = None
    # drive
    drive_usage_gb: float | None = None
    drive_trash_gb: float | None = None
    # printer
    printer_page_counter: int | None = None
    printer_serial: str | None = None


class DigitalUsageBatchRequest(BaseModel):
    id_token: str
    events: list[DigitalUsageEvent]


class DigitalUsageBatchResponse(BaseModel):
    accepted: int


class SensorConfigResponse(BaseModel):
    version: str = "1"
    bindingCodeTTL: int = Field(default=BINDING_CODE_TTL_SECONDS, examples=[300])
    accessTokenTTL: int = Field(default=AGENT_ACCESS_TOKEN_EXPIRE_SECONDS, examples=[3600])
    refreshTokenTTL: int = Field(
        default=AGENT_REFRESH_TOKEN_EXPIRE_DAYS * 86400, examples=[7776000]
    )
    computerUsageRecordInterval: int = 60
    driveQuotaInterval: int = 24 * 3600
    checkInterval: int = 60
    thresholdCount: int = 60
    maxAge: int = 24 * 3600
    printerPollInterval: int = 300
    uploadBatchMax: int = 720
