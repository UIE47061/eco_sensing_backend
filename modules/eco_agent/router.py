from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException

from db.pool import get_pool
from modules.eco_agent.auth import (
    AGENT_REFRESH_TOKEN_EXPIRE_DAYS,
    claim_binding_code,
    create_agent_access_token,
    create_device_binding,
    create_or_refresh_binding_code,
    find_active_device_binding_by_refresh_token,
    find_binding_code,
    find_device_binding_by_id,
    find_device_binding_by_id_token,
    get_current_device_binding,
    hash_device_secret,
    link_binding_code,
    list_device_bindings_for_employee,
    mint_tokens_for_binding_code,
    release_binding_code_claim,
    revoke_active_device_bindings_for_device,
    revoke_device_binding,
    touch_device_binding_last_seen,
    upsert_device,
)
from modules.eco_sensing_app.app_auth.service import get_current_employee
from modules.eco_agent.service import upsert_batch
from modules.eco_agent.schema import (
    AgentTokenRefreshRequest,
    AgentTokenRefreshResponse,
    BindingCodeRequest,
    BindingCodeResponse,
    BindingCodeTokenResponse,
    BindRequest,
    BindResponse,
    DeviceBindingSummary,
    DigitalUsageBatchRequest,
    DigitalUsageBatchResponse,
    RevokeResponse,
    SensorConfigResponse,
)

router = APIRouter(prefix="/api/agent", tags=["Agent"])


# ---- Device binding chain (v26 §4.4.2) -----------------------------------


@router.post("/binding-code", response_model=BindingCodeResponse)
def request_binding_code(payload: BindingCodeRequest) -> BindingCodeResponse:
    upsert_device(payload.device_uuid)
    row, device_secret = create_or_refresh_binding_code(payload.device_uuid)
    return BindingCodeResponse(
        code=row["code"],
        device_secret=device_secret,
        expires_at=row["expires_at"],
    )


def _binding_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Binding code not found or expired")


def _parse_timestamptz(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@router.post("/bind", response_model=BindResponse)
def bind_device(
    payload: BindRequest,
    employee_id: UUID = Depends(get_current_employee),
) -> BindResponse:
    binding_code = find_binding_code(payload.code)
    if binding_code is None or binding_code["status"] != "pending":
        raise _binding_not_found()
    if _parse_timestamptz(binding_code["expires_at"]) <= datetime.now(timezone.utc):
        raise _binding_not_found()

    binding_code_id = UUID(binding_code["id"])
    device_id = UUID(binding_code["device_id"])

    # 先搶條件式核銷,再建綁定:並發的第二個 ② 在此即被擋下,不會多建 device_binding。
    if not claim_binding_code(binding_code_id, employee_id):
        raise _binding_not_found()

    try:
        revoke_active_device_bindings_for_device(device_id)
        device_binding = create_device_binding(employee_id, device_id)
    except Exception:
        release_binding_code_claim(binding_code_id)
        raise
    link_binding_code(binding_code_id, UUID(device_binding["id"]))

    return BindResponse()


@router.get("/binding-code/{code}/token", response_model=BindingCodeTokenResponse)
def get_binding_code_token(
    code: str,
    x_device_secret: str = Header(...),
) -> BindingCodeTokenResponse:
    binding_code = find_binding_code(code)
    if binding_code is None:
        raise _binding_not_found()
    if _parse_timestamptz(binding_code["expires_at"]) <= datetime.now(timezone.utc):
        raise _binding_not_found()
    if binding_code.get("device_secret_hash") != hash_device_secret(x_device_secret):
        raise HTTPException(status_code=401, detail="Invalid device secret")

    # consumed 但尚未回填 device_binding_id = ② 仍在建立綁定中,對 Agent 而言等同未完成。
    if binding_code["status"] == "pending" or not binding_code.get("device_binding_id"):
        return BindingCodeTokenResponse(status="pending")

    access_token, refresh_token, expires_in, id_token = mint_tokens_for_binding_code(binding_code)
    return BindingCodeTokenResponse(
        status="consumed",
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
        id_token=id_token,
    )


@router.post("/token/refresh", response_model=AgentTokenRefreshResponse)
def refresh_agent_token(payload: AgentTokenRefreshRequest) -> AgentTokenRefreshResponse:
    device_binding = find_active_device_binding_by_refresh_token(payload.refresh_token)
    if device_binding is None:
        raise HTTPException(status_code=401, detail="Refresh token invalid or revoked")

    bound_at = _parse_timestamptz(device_binding["bound_at"])
    if bound_at + timedelta(days=AGENT_REFRESH_TOKEN_EXPIRE_DAYS) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token expired")

    access_token, expires_in = create_agent_access_token(UUID(device_binding["id"]))
    return AgentTokenRefreshResponse(access_token=access_token, expires_in=expires_in)


@router.post("/unbind", response_model=RevokeResponse)
def unbind_current_device(
    device_binding: dict[str, Any] = Depends(get_current_device_binding),
) -> RevokeResponse:
    """員工端於 Agent 點「解除綁定」(v33 §4.4.2 Session 與登出):Agent 清本機憑證前呼叫,
    通知後端標記解綁。綁定由 Agent Access Token 解出,body 不帶任何 id;已撤銷者由
    get_current_device_binding 回 403,Agent 依既有語意清憑證即可。
    """
    return RevokeResponse(revoked=revoke_device_binding(UUID(device_binding["id"])))


@router.get("/device-bindings", response_model=list[DeviceBindingSummary])
def list_my_device_bindings(
    employee_id: UUID = Depends(get_current_employee),
) -> list[DeviceBindingSummary]:
    """App 列出本人綁定過的裝置(含已撤銷),供選擇要遠端解綁哪一台。"""
    return [DeviceBindingSummary(**row) for row in list_device_bindings_for_employee(employee_id)]


@router.post("/device-bindings/{device_binding_id}/revoke", response_model=RevokeResponse)
def revoke_device(
    device_binding_id: UUID,
    employee_id: UUID = Depends(get_current_employee),
) -> RevokeResponse:
    """App 端遠端解綁(裝置遺失、換機但舊機已不可用)。現階段**僅限本人**:非本人的綁定
    一律回 404(不洩漏該 id 是否存在)。企業端/IT 撤銷他人裝置待企業端認證機制定案後補上
    (docs/eco_sensing_app/auth/Eco-Sensing_驗證機制_端點關係表.md §4.1、§4.2)。
    """
    device_binding = find_device_binding_by_id(device_binding_id)
    if device_binding is None or device_binding.get("employee_id") != str(employee_id):
        raise HTTPException(status_code=404, detail="Device binding not found")
    return RevokeResponse(revoked=revoke_device_binding(device_binding_id))


# ---- Centralized config (v26 §4.4.4, minimal P1 slice) -------------------


@router.get("/sensor_config", response_model=SensorConfigResponse)
def get_sensor_config() -> SensorConfigResponse:
    return SensorConfigResponse()


# ---- Ingest batch (v26 §4.4.3, [D12]/[D14]/[D15]/[D16]) -------------------


@router.post("/digital-usage/batch", response_model=DigitalUsageBatchResponse)
async def create_digital_usage_batch(
    payload: DigitalUsageBatchRequest,
    device_binding: dict[str, Any] = Depends(get_current_device_binding),
) -> DigitalUsageBatchResponse:
    body_binding = find_device_binding_by_id_token(payload.id_token)
    if body_binding is None or body_binding["id"] != device_binding["id"]:
        raise HTTPException(status_code=401, detail="id_token does not match authenticated device")

    pool = get_pool()
    accepted = await upsert_batch(
        pool,
        UUID(device_binding["employee_id"]),
        UUID(device_binding["device_id"]),
        [event.model_dump(mode="json") for event in payload.events],
    )
    touch_device_binding_last_seen(UUID(device_binding["id"]))

    return DigitalUsageBatchResponse(accepted=accepted)
