from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class RunRecord:
    id: str
    experiment_id: str
    configuration_id: str
    status: str
    evaluator_version: str
    dataset_version: int
    dataset_checksum: str = ""
    configuration: dict = field(default_factory=dict)
    code_version: str = ""
    created_by_user_id: str | None = None
    metrics: dict = field(default_factory=dict)
    error: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    attempts: int = 0
