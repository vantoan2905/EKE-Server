from datetime import datetime

from pydantic import BaseModel

from ..company import Company


class CompanyResponse(BaseModel):
    id: str
    name: str
    abbr: str
    currency: str
    default_warehouse_id: str | None
    created_at: datetime | None

    @classmethod
    def of(cls, company: Company) -> "CompanyResponse":
        return cls.model_validate(company, from_attributes=True)
