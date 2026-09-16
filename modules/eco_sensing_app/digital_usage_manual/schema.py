from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


# App 手動上傳用紙量(共用印表機補位路徑,context 文件 v26 §4.4 [D16])。
# path_type/sensing_mode/employee_id 一律由後端固定寫入,不接受 client 指定。
class DigitalUsageCreate(BaseModel):
    usage_date: date
    print_pages: int = Field(..., ge=0, examples=[42])
    collected_at: datetime | None = None
    factor_id: UUID | None = None
    co2e_kg: float | None = None


class DigitalUsageUpdate(BaseModel):
    print_pages: int | None = None
    collected_at: datetime | None = None
    factor_id: UUID | None = None
    co2e_kg: float | None = None
