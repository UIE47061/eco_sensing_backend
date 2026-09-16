from uuid import UUID

from pydantic import BaseModel, Field


class CompanyCreate(BaseModel):
    name: str = Field(..., examples=["Eco Sensing Inc."])
    baseline_year: int | None = Field(default=None, examples=[2024])
    net_zero_year: int | None = Field(default=None, examples=[2050])


class CompanyUpdate(BaseModel):
    name: str | None = None
    baseline_year: int | None = None
    net_zero_year: int | None = None


class DepartmentCreate(BaseModel):
    company_id: UUID
    name: str = Field(..., examples=["Operations"])
    primary_metric: str | None = Field(default=None, examples=["co2e_kg"])


class DepartmentUpdate(BaseModel):
    company_id: UUID | None = None
    name: str | None = None
    primary_metric: str | None = None


class EmployeeCreate(BaseModel):
    department_id: UUID
    display_name: str = Field(..., examples=["Alex Chen"])
    email: str = Field(..., examples=["alex@example.com"])
    level: int = 1
    carbon_coin: int = 0


class EmployeeUpdate(BaseModel):
    department_id: UUID | None = None
    display_name: str | None = None
    email: str | None = None
    level: int | None = None
    carbon_coin: int | None = None


class RevokeSessionsResponse(BaseModel):
    revoked_count: int
