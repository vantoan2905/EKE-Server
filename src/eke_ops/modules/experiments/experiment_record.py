from dataclasses import dataclass
from datetime import datetime

from .configuration_record import ConfigurationRecord


@dataclass(frozen=True)
class ExperimentRecord:
    id: str
    name: str
    organization_id: str
    dataset_id: str
    dataset_version: int
    configurations: tuple[ConfigurationRecord, ...]
    created_at: datetime | None = None

    def configuration(self, configuration_id: str) -> ConfigurationRecord | None:
        return next((item for item in self.configurations if item.id == configuration_id), None)
