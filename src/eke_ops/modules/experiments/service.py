"""Authorize, audit and run experiments within the caller's organization."""

import re
from collections.abc import Callable
from uuid import uuid4

from eke_ops.modules.evaluation import DatasetIssue, DatasetSnapshot, validate_dataset
from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal, check_authorization
from eke_ops.modules.identity.ports import AuditDecision

from .case_result_record import CaseResultRecord
from .configuration_record import ConfigurationRecord
from .experiment_not_found import ExperimentNotFound
from .experiment_record import ExperimentRecord
from .experiment_rejected import ExperimentRejected
from .ports import ExperimentStore
from .run_record import RunRecord
from .runner import ExperimentRunner

ACTION = "experiment:run"


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:40] or "config"


class ExperimentService:
    def __init__(
        self,
        store: ExperimentStore,
        runner: ExperimentRunner,
        audit: AuditDecision,
        find_principal: Callable[[str], Principal | None],
        readable_chunks: Callable[[Principal], frozenset[str]],
    ) -> None:
        self.store = store
        self.runner = runner
        self.audit = audit
        self.find_principal = find_principal
        self.readable_chunks = readable_chunks

    def _require(
        self, principal: Principal, organization_id: str, resource: str, resource_id: str | None
    ) -> None:
        """Deny other tenants as not found so experiment IDs are not disclosed."""
        allowed, reason = check_authorization(
            principal, ACTION, DocumentScope(organization_id, organization_id)
        )
        if not allowed:
            self.audit(principal, ACTION, resource, resource_id, False, reason)
            if reason == "tenant_denied":
                raise ExperimentNotFound()
            raise AuthorizationDenied(reason)

    def _experiment(self, principal: Principal, experiment_id: str) -> ExperimentRecord:
        experiment = self.store.get_experiment(experiment_id)
        if experiment is None:
            self._require(principal, principal.organization_id, "experiment", experiment_id)
            raise ExperimentNotFound()
        self._require(principal, experiment.organization_id, "experiment", experiment_id)
        return experiment

    def _dataset(self, principal: Principal, dataset_id: str) -> DatasetSnapshot:
        dataset = self.store.load_dataset(dataset_id)
        organization_id = dataset.organization_id if dataset else principal.organization_id
        self._require(principal, organization_id, "evaluation_dataset", dataset_id)
        if dataset is None:
            raise ExperimentNotFound()
        return dataset

    def list_experiments(self, principal: Principal) -> list[ExperimentRecord]:
        self._require(principal, principal.organization_id, "experiment", None)
        return self.store.list_experiments(principal.organization_id)

    def get_experiment(self, principal: Principal, experiment_id: str) -> ExperimentRecord:
        return self._experiment(principal, experiment_id)

    def create_experiment(
        self,
        principal: Principal,
        name: str,
        dataset_id: str,
        configurations: list[ConfigurationRecord],
    ) -> ExperimentRecord:
        dataset = self._dataset(principal, dataset_id)
        experiment_id = f"experiment-{uuid4().hex[:12]}"
        # Configuration IDs are global keys, so prefix them with the experiment ID.
        records = [
            ConfigurationRecord(
                f"{experiment_id}-"
                + _slug(
                    item.id
                    or "-".join(
                        [item.options.get("pipeline", "rag"), item.retriever, f"k{item.top_k}"]
                        + [item.answer_mode]
                    )
                ),
                # A generated ID omits options; give configurations that differ only
                # in options their own IDs.
                item.retriever,
                item.top_k,
                item.options,
            )
            for item in configurations
        ]
        if len({item.id for item in records}) != len(records):
            raise ExperimentRejected("configuration IDs must be unique within an experiment")
        experiment = self.store.create_experiment(
            ExperimentRecord(
                id=experiment_id,
                name=name,
                organization_id=dataset.organization_id,
                dataset_id=dataset.id,
                dataset_version=dataset.version,
                configurations=tuple(records),
            ),
            principal.user_id,
        )
        self.audit(principal, ACTION, "experiment", experiment.id, True, "created")
        return experiment

    def start_run(
        self,
        principal: Principal,
        experiment_id: str,
        configuration_id: str,
        background: bool = False,
    ) -> RunRecord:
        """Run now, or queue the run for the worker and return it as `queued`."""
        experiment = self._experiment(principal, experiment_id)
        configuration = experiment.configuration(configuration_id)
        if configuration is None:
            raise ExperimentRejected("unknown configuration for this experiment")
        if background:
            run = self.runner.prepare(experiment, configuration, principal.user_id, "queued")
        else:
            run = self.runner.run(experiment, configuration, principal.user_id)
        self.audit(principal, ACTION, "experiment_run", run.id, True, run.status)
        return run

    def process_next(self) -> bool:
        """Worker entry point: execute one queued run; False when none is waiting."""
        run = self.store.claim_run()
        if run is None:
            return False
        experiment = self.store.get_experiment(run.experiment_id)
        if experiment is None:
            self.store.finish_run(run.id, "failed", {}, "experiment_not_found", [], run.attempts)
        else:
            self.runner.execute(run, experiment)
        return True

    def list_runs(self, principal: Principal, experiment_id: str) -> list[RunRecord]:
        self._experiment(principal, experiment_id)
        return self.store.list_runs(experiment_id)

    def get_run(self, principal: Principal, run_id: str) -> RunRecord:
        run = self.store.get_run(run_id)
        if run is None:
            self._require(principal, principal.organization_id, "experiment_run", run_id)
            raise ExperimentNotFound()
        self._experiment(principal, run.experiment_id)
        return run

    def list_results(self, principal: Principal, run_id: str) -> list[CaseResultRecord]:
        self.get_run(principal, run_id)
        return self.store.list_results(run_id)

    def validate_dataset(
        self, principal: Principal, dataset_id: str
    ) -> tuple[DatasetSnapshot, list[DatasetIssue]]:
        dataset = self._dataset(principal, dataset_id)
        return dataset, validate_dataset(dataset, self.find_principal, self.readable_chunks)
