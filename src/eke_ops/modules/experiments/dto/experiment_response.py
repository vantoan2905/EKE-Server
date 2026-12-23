from datetime import datetime

from pydantic import BaseModel

from ..experiment_record import ExperimentRecord
from .configuration_response import ConfigurationResponse


class ExperimentResponse(BaseModel):
    id: str
    name: str
    dataset_id: str
    dataset_version: int
    created_at: datetime | None
    configurations: list[ConfigurationResponse]

    @classmethod
    def of(cls, record: ExperimentRecord) -> "ExperimentResponse":
        return cls(
            id=record.id,
            name=record.name,
            dataset_id=record.dataset_id,
            dataset_version=record.dataset_version,
            created_at=record.created_at,
            configurations=[ConfigurationResponse.of(item) for item in record.configurations],
        )
