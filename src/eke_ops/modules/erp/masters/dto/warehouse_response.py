from pydantic import BaseModel

from ..warehouse import Warehouse


class WarehouseResponse(BaseModel):
    id: str
    company_id: str
    name: str
    disabled: bool

    @classmethod
    def of(cls, warehouse: Warehouse) -> "WarehouseResponse":
        return cls.model_validate(warehouse, from_attributes=True)
