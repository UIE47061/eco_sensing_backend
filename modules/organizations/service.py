from typing import Any
from uuid import UUID

from modules.eco_sensing_app.app_auth.service import revoke_sessions_for_employee
from shared.crud import create_record, delete_record, get_record, list_records, update_record


def list_companies(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return list_records("company", limit=limit, offset=offset)


def create_company(payload: dict[str, Any]) -> dict[str, Any]:
    return create_record("company", payload)


def get_company(company_id: UUID) -> dict[str, Any]:
    return get_record("company", company_id)


def update_company(company_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    return update_record("company", company_id, payload)


def delete_company(company_id: UUID) -> dict[str, Any]:
    return delete_record("company", company_id)


def list_departments(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return list_records("department", limit=limit, offset=offset)


def create_department(payload: dict[str, Any]) -> dict[str, Any]:
    return create_record("department", payload)


def get_department(department_id: UUID) -> dict[str, Any]:
    return get_record("department", department_id)


def update_department(department_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    return update_record("department", department_id, payload)


def delete_department(department_id: UUID) -> dict[str, Any]:
    return delete_record("department", department_id)


def list_employees(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return list_records("employee", limit=limit, offset=offset)


def create_employee(payload: dict[str, Any]) -> dict[str, Any]:
    return create_record("employee", payload)


def get_employee(employee_id: UUID) -> dict[str, Any]:
    return get_record("employee", employee_id)


def update_employee(employee_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    return update_record("employee", employee_id, payload)


def delete_employee(employee_id: UUID) -> dict[str, Any]:
    return delete_record("employee", employee_id)


def revoke_employee_sessions(employee_id: UUID) -> int:
    """離職／裝置遺失:撤銷該員工所有 App Refresh(§5、B4)。"""
    return revoke_sessions_for_employee(employee_id)
