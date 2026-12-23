"""SQLAlchemy persistence for datasets, experiments, runs and case results."""

from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import (
    EvaluationCase,
    EvaluationDataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentResult,
    ExperimentRun,
)
from eke_ops.modules.evaluation import DatasetSnapshot, EvaluationCaseSpec

from .case_result_record import CaseResultRecord
from .configuration_record import ConfigurationRecord
from .experiment_record import ExperimentRecord
from .run_record import RunRecord


def _run(row: ExperimentRun) -> RunRecord:
    return RunRecord(
        id=row.id,
        experiment_id=row.experiment_id,
        configuration_id=row.configuration_id,
        status=row.status,
        evaluator_version=row.evaluator_version,
        dataset_version=row.dataset_version,
        dataset_checksum=row.dataset_checksum,
        configuration=row.configuration or {},
        code_version=row.code_version,
        created_by_user_id=row.created_by_user_id,
        metrics=row.metrics or {},
        error=row.error,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
        attempts=row.attempts,
    )


RUN_CHANNEL = "eke_experiment_runs"


class ExperimentRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def load_dataset(self, dataset_id: str) -> DatasetSnapshot | None:
        with Session(self.engine) as session:
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset is None:
                return None
            cases = session.scalars(
                select(EvaluationCase)
                .where(EvaluationCase.dataset_id == dataset_id)
                .order_by(EvaluationCase.id)
            )
            return DatasetSnapshot(
                id=dataset.id,
                version=dataset.version,
                organization_id=dataset.organization_id,
                cases=tuple(
                    EvaluationCaseSpec(
                        id=case.id,
                        user_id=case.user_id,
                        question=case.question,
                        authorized_relevant_chunk_ids=tuple(case.authorized_relevant_chunk_ids),
                        expected_answer=case.expected_answer,
                        expected_citation_chunk_ids=tuple(case.expected_citation_chunk_ids),
                    )
                    for case in cases
                ),
            )

    def _experiment(self, session: Session, row: Experiment) -> ExperimentRecord:
        configurations = session.scalars(
            select(ExperimentConfiguration)
            .where(ExperimentConfiguration.experiment_id == row.id)
            .order_by(ExperimentConfiguration.id)
        )
        return ExperimentRecord(
            id=row.id,
            name=row.name,
            organization_id=row.organization_id,
            dataset_id=row.dataset_id,
            dataset_version=row.dataset_version,
            configurations=tuple(
                ConfigurationRecord(item.id, item.retriever, item.top_k, item.options or {})
                for item in configurations
            ),
            created_at=row.created_at,
        )

    def get_experiment(self, experiment_id: str) -> ExperimentRecord | None:
        with Session(self.engine) as session:
            row = session.get(Experiment, experiment_id)
            return self._experiment(session, row) if row else None

    def list_experiments(self, organization_id: str) -> list[ExperimentRecord]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(Experiment)
                .where(Experiment.organization_id == organization_id)
                .order_by(Experiment.created_at.desc(), Experiment.id)
            )
            return [self._experiment(session, row) for row in rows]

    def create_experiment(
        self, experiment: ExperimentRecord, created_by_user_id: str | None
    ) -> ExperimentRecord:
        with Session(self.engine) as session, session.begin():
            session.add(
                Experiment(
                    id=experiment.id,
                    name=experiment.name,
                    organization_id=experiment.organization_id,
                    dataset_id=experiment.dataset_id,
                    dataset_version=experiment.dataset_version,
                    created_by_user_id=created_by_user_id,
                )
            )
            session.flush()
            session.add_all(
                ExperimentConfiguration(
                    id=item.id,
                    experiment_id=experiment.id,
                    retriever=item.retriever,
                    top_k=item.top_k,
                    options=item.options,
                )
                for item in experiment.configurations
            )
        return self.get_experiment(experiment.id)

    def start_run(self, run: RunRecord) -> RunRecord:
        with Session(self.engine) as session, session.begin():
            row = ExperimentRun(
                id=run.id,
                experiment_id=run.experiment_id,
                configuration_id=run.configuration_id,
                status=run.status,
                evaluator_version=run.evaluator_version,
                dataset_version=run.dataset_version,
                dataset_checksum=run.dataset_checksum,
                configuration=run.configuration,
                code_version=run.code_version,
                created_by_user_id=run.created_by_user_id,
                metrics={},
                started_at=func.now() if run.status == "running" else None,
            )
            session.add(row)
            session.flush()
            if run.status == "queued":
                session.execute(select(func.pg_notify(RUN_CHANNEL, run.id)))
            session.refresh(row)
            return _run(row)

    def claim_run(self) -> RunRecord | None:
        """Lease the oldest queued run, or one whose worker stopped renewing its lease."""
        with Session(self.engine) as session, session.begin():
            row = session.scalar(
                select(ExperimentRun)
                .where(
                    or_(
                        ExperimentRun.status == "queued",
                        and_(
                            ExperimentRun.status == "running",
                            ExperimentRun.lease_until < func.now(),
                        ),
                    )
                )
                .order_by(ExperimentRun.created_at, ExperimentRun.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is None:
                return None
            row.status = "running"
            row.attempts += 1
            row.lease_until = func.now() + timedelta(minutes=30)
            row.started_at = func.now()
            session.flush()
            session.refresh(row)
            return _run(row)

    def finish_run(
        self,
        run_id: str,
        status: str,
        metrics: dict,
        error: str | None,
        results: Sequence[CaseResultRecord],
        attempts: int | None = None,
    ) -> RunRecord:
        with Session(self.engine) as session, session.begin():
            row = session.get(ExperimentRun, run_id, with_for_update=True)
            if attempts is not None and row.attempts != attempts:
                # Another worker reclaimed the run after this lease expired.
                return _run(row)
            row.status, row.metrics, row.error = status, metrics, error
            row.finished_at = func.now()
            row.lease_until = None
            session.execute(delete(ExperimentResult).where(ExperimentResult.run_id == run_id))
            session.add_all(
                ExperimentResult(
                    run_id=run_id,
                    case_id=result.case_id,
                    retrieved_chunk_ids=list(result.retrieved_chunk_ids),
                    answer_citation_chunk_ids=list(result.answer_citation_chunk_ids),
                    latency_ms=result.latency_ms,
                    input_tokens=result.input_tokens,
                    output_tokens=result.output_tokens,
                    metrics=result.metrics,
                    access_violation_chunk_ids=list(result.access_violation_chunk_ids),
                    abstained=result.abstained,
                    error=result.error,
                )
                for result in results
            )
            session.flush()
            session.refresh(row)
            return _run(row)

    def get_run(self, run_id: str) -> RunRecord | None:
        with Session(self.engine) as session:
            row = session.get(ExperimentRun, run_id)
            return _run(row) if row else None

    def list_runs(self, experiment_id: str) -> list[RunRecord]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(ExperimentRun)
                .where(ExperimentRun.experiment_id == experiment_id)
                .order_by(ExperimentRun.created_at.desc(), ExperimentRun.id)
            )
            return [_run(row) for row in rows]

    def list_results(self, run_id: str) -> list[CaseResultRecord]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(ExperimentResult)
                .where(ExperimentResult.run_id == run_id)
                .order_by(ExperimentResult.case_id)
            )
            return [
                CaseResultRecord(
                    case_id=row.case_id,
                    retrieved_chunk_ids=tuple(row.retrieved_chunk_ids),
                    answer_citation_chunk_ids=tuple(row.answer_citation_chunk_ids),
                    latency_ms=row.latency_ms,
                    input_tokens=row.input_tokens,
                    output_tokens=row.output_tokens,
                    metrics=row.metrics or {},
                    access_violation_chunk_ids=tuple(row.access_violation_chunk_ids),
                    abstained=row.abstained,
                    error=row.error,
                )
                for row in rows
            ]
