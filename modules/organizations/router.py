from typing import Any
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from modules.organizations import service
from modules.organizations.schema import (
    CompanyCreate,
    CompanyUpdate,
    DepartmentCreate,
    DepartmentUpdate,
    EmployeeCreate,
    EmployeeUpdate,
    RevokeSessionsResponse,
)

router = APIRouter(prefix="/api", tags=["Organizations"])


def dump_payload(payload: BaseModel) -> dict[str, Any]:
    return payload.model_dump(exclude_none=True, mode="json")


@router.get("/companies")
def list_companies(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return service.list_companies(limit=limit, offset=offset)


@router.post("/companies", status_code=201)
def create_company(payload: CompanyCreate) -> dict[str, Any]:
    return service.create_company(dump_payload(payload))


@router.get("/companies/{company_id}")
def get_company(company_id: UUID) -> dict[str, Any]:
    return service.get_company(company_id)


@router.patch("/companies/{company_id}")
def update_company(company_id: UUID, payload: CompanyUpdate) -> dict[str, Any]:
    return service.update_company(company_id, dump_payload(payload))


@router.delete("/companies/{company_id}")
def delete_company(company_id: UUID) -> dict[str, Any]:
    return service.delete_company(company_id)


@router.get("/departments")
def list_departments(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return service.list_departments(limit=limit, offset=offset)


@router.post("/departments", status_code=201)
def create_department(payload: DepartmentCreate) -> dict[str, Any]:
    return service.create_department(dump_payload(payload))


@router.get("/departments/{department_id}")
def get_department(department_id: UUID) -> dict[str, Any]:
    return service.get_department(department_id)


@router.patch("/departments/{department_id}")
def update_department(department_id: UUID, payload: DepartmentUpdate) -> dict[str, Any]:
    return service.update_department(department_id, dump_payload(payload))


@router.delete("/departments/{department_id}")
def delete_department(department_id: UUID) -> dict[str, Any]:
    return service.delete_department(department_id)


@router.get("/employees")
def list_employees(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return service.list_employees(limit=limit, offset=offset)


@router.post("/employees", status_code=201)
def create_employee(payload: EmployeeCreate) -> dict[str, Any]:
    return service.create_employee(dump_payload(payload))


@router.get("/employees/{employee_id}")
def get_employee(employee_id: UUID) -> dict[str, Any]:
    return service.get_employee(employee_id)


@router.patch("/employees/{employee_id}")
def update_employee(employee_id: UUID, payload: EmployeeUpdate) -> dict[str, Any]:
    return service.update_employee(employee_id, dump_payload(payload))


@router.delete("/employees/{employee_id}")
def delete_employee(employee_id: UUID) -> dict[str, Any]:
    return service.delete_employee(employee_id)


@router.post("/employees/{employee_id}/revoke-sessions")
def revoke_employee_sessions(employee_id: UUID) -> RevokeSessionsResponse:
    """離職／裝置遺失:撤銷該員工所有 App Refresh(§5、B4)。"""
    return RevokeSessionsResponse(revoked_count=service.revoke_employee_sessions(employee_id))
