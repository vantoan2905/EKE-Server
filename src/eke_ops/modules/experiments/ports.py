"""Persistence contract used by the experiment runner and service."""

from collections.abc import Sequence
from typing import Protocol

from eke_ops.modules.evaluation import DatasetSnapshot

from .case_result_record import CaseResultRecord
from .experiment_record import ExperimentRecord
from .run_record import RunRecord


class ExperimentStore(Protocol):
    def load_dataset(self, dataset_id: str) -> DatasetSnapshot | None: ...

    def get_experiment(self, experiment_id: str) -> ExperimentRecord | None: ...

    def list_experiments(self, organization_id: str) -> list[ExperimentRecord]: ...

    def create_experiment(
        self, experiment: ExperimentRecord, created_by_user_id: str | None
    ) -> ExperimentRecord: ...

    def start_run(self, run: RunRecord) -> RunRecord: ...

    def finish_run(
        self,
        run_id: str,
        status: str,
        metrics: dict,
        error: str | None,
        results: Sequence[CaseResultRecord],
        attempts: int | None = None,
    ) -> RunRecord: ...

    def claim_run(self) -> RunRecord | None: ...

    def get_run(self, run_id: str) -> RunRecord | None: ...

    def list_runs(self, experiment_id: str) -> list[RunRecord]: ...

    def list_results(self, run_id: str) -> list[CaseResultRecord]: ...
