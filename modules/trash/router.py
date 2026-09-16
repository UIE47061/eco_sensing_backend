from uuid import UUID

from fastapi import APIRouter

from modules.trash.service import create_trash_session, upload_trash_raw_data, update_trash_session_status
from modules.trash.schema import (
    TrashRawDataRequest,
    TrashSessionStatusRequest,
    TrashSessionStatusResponse,
)

router = APIRouter(prefix="/trash", tags=["Trash"])


@router.patch("/{session_id}/status", response_model=TrashSessionStatusResponse)
def patch_status(session_id: UUID, request: TrashSessionStatusRequest) -> dict[str, object]:
    return update_trash_session_status(session_id, request.status)


@router.post("/session")
def create_session() -> dict[str, object]:
    return create_trash_session()


@router.post("/{session_id}/raw-data")
def upload_raw_data(session_id: UUID, request: TrashRawDataRequest) -> dict[str, object]:
    return upload_trash_raw_data(session_id, request.model_dump(mode="json"))
