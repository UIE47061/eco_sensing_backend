from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from modules.eco_sensing_app.app_auth.service import get_current_employee
from shared.crud import create_record, delete_record, get_record, list_records, update_record
from modules.travel_records.schema import (
    TravelRecordCreate,
    TravelRecordPreviewRequest,
    TravelRecordPreviewResponse,
    TravelRecordUpdate,
)
from modules.travel_records.travel_estimate import estimate_travel

router = APIRouter(prefix="/api", tags=["Travel Records"])


def dump_payload(payload: BaseModel) -> dict[str, Any]:
    return payload.model_dump(exclude_none=True, mode="json")


@router.get("/travel-records")
def list_travel_records(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return list_records("travel_record", limit=limit, offset=offset)


@router.post("/travel-records/preview")
def preview_travel_record(
    payload: TravelRecordPreviewRequest,
    _: UUID = Depends(get_current_employee),
) -> TravelRecordPreviewResponse:
    return estimate_travel(payload)


@router.post("/travel-records", status_code=201)
def create_travel_record(
    payload: TravelRecordCreate,
    employee_id: UUID = Depends(get_current_employee),
) -> dict[str, Any]:
    data = dump_payload(payload)
    data["employee_id"] = str(employee_id)
    return create_record("travel_record", data)


@router.get("/travel-records/{record_id}")
def get_travel_record(record_id: UUID) -> dict[str, Any]:
    return get_record("travel_record", record_id)


@router.patch("/travel-records/{record_id}")
def update_travel_record(
    record_id: UUID,
    payload: TravelRecordUpdate,
    _: UUID = Depends(get_current_employee),
) -> dict[str, Any]:
    return update_record("travel_record", record_id, dump_payload(payload))


@router.delete("/travel-records/{record_id}")
def delete_travel_record(record_id: UUID) -> dict[str, Any]:
    return delete_record("travel_record", record_id)
