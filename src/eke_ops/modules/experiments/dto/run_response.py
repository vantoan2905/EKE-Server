from dataclasses import asdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from ..run_record import RunRecord


class RunResponse(BaseModel):
    id: str
    experiment_id: str
    configuration_id: str
    status: str
    evaluator_version: str
    dataset_version: int
    dataset_checksum: str
    code_version: str
    configuration: dict[str, Any]
    metrics: dict[str, Any]
    error: str | None
    created_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, record: RunRecord) -> "RunResponse":
        values = asdict(record)
        values.pop("created_by_user_id")
        return cls(**values)
