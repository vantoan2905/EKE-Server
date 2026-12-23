"""Run every case of an experiment's dataset with one configuration."""

import logging
import time
from collections.abc import Callable, Mapping
from uuid import uuid4

from eke_ops.modules.agents.rag import ABSTAIN
from eke_ops.modules.chatbot.answer_model_unavailable import AnswerModelUnavailable
from eke_ops.modules.chatbot.dto import AskRequest, AskResponse
from eke_ops.modules.evaluation import (
    EVALUATOR_VERSION,
    CaseScore,
    EvaluationCaseSpec,
    score_case,
    summarize,
    validate_dataset,
)
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import Retriever

from .case_result_record import CaseResultRecord
from .configuration_record import ConfigurationRecord
from .experiment_record import ExperimentRecord
from .ports import ExperimentStore
from .recording_retriever import RecordingRetriever
from .run_record import RunRecord

Answerer = Callable[[Principal, AskRequest], AskResponse]
AnswererFactory = Callable[[Retriever, str], Answerer]

logger = logging.getLogger(__name__)


class RunFailed(Exception):
    def __init__(self, error: str, metrics: dict | None = None) -> None:
        super().__init__(error)
        self.error = error
        self.metrics = metrics or {}


class ExperimentRunner:
    """Synchronous runner for small datasets; it records every attempt, failed or not."""

    def __init__(
        self,
        store: ExperimentStore,
        find_principal: Callable[[str], Principal | None],
        readable_chunks: Callable[[Principal], frozenset[str]],
        retrievers: Mapping[str, Callable[[dict], Retriever]],
        answerer: AnswererFactory,
        code_version: Callable[[], str],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.store = store
        self.find_principal = find_principal
        self.readable_chunks = readable_chunks
        self.retrievers = retrievers
        self.answerer = answerer
        self.code_version = code_version
        self.clock = clock

    def run(
        self,
        experiment: ExperimentRecord,
        configuration: ConfigurationRecord,
        requested_by: str | None = None,
    ) -> RunRecord:
        dataset = self.store.load_dataset(experiment.dataset_id)
        run = self.store.start_run(
            RunRecord(
                id=f"run-{uuid4().hex[:16]}",
                experiment_id=experiment.id,
                configuration_id=configuration.id,
                status="running",
                evaluator_version=EVALUATOR_VERSION,
                dataset_version=experiment.dataset_version,
                dataset_checksum=dataset.checksum if dataset else "",
                configuration=configuration.snapshot(),
                code_version=self.code_version(),
                created_by_user_id=requested_by,
            )
        )
        results: list[CaseResultRecord] = []
        try:
            if dataset is None:
                raise RunFailed("dataset_not_found")
            if dataset.version != experiment.dataset_version:
                raise RunFailed(
                    "dataset_version_mismatch",
                    {"expected": experiment.dataset_version, "found": dataset.version},
                )
            if dataset.organization_id != experiment.organization_id:
                raise RunFailed("dataset_tenant_mismatch")
            issues = validate_dataset(dataset, self.find_principal, self.readable_chunks)
            if issues:
                raise RunFailed(
                    "dataset_invalid",
                    {
                        "dataset_issues": [
                            {"case_id": i.case_id, "code": i.code, "chunk_ids": list(i.chunk_ids)}
                            for i in issues
                        ]
                    },
                )
            create_retriever = self.retrievers.get(configuration.retriever)
            if create_retriever is None:
                raise RunFailed(f"retriever_unavailable:{configuration.retriever}")
            retriever = RecordingRetriever(create_retriever(configuration.options))
            answer = self.answerer(retriever, configuration.answer_mode)
            scores: list[CaseScore] = []
            errors = 0
            for case in dataset.cases:
                result, score = self._run_case(case, configuration, retriever, answer)
                results.append(result)
                if score is None:
                    errors += 1
                else:
                    scores.append(score)
            metrics = summarize(scores, errors)
            status = "succeeded" if errors == 0 else "failed"
            error = None if errors == 0 else "case_errors"
        except RunFailed as exc:
            status, metrics, error = "failed", exc.metrics, exc.error
        except AnswerModelUnavailable as exc:
            status, metrics, error = "failed", {}, f"answer_model_unavailable:{exc}"
        return self.store.finish_run(run.id, status, metrics, error, results)

    def _run_case(
        self,
        case: EvaluationCaseSpec,
        configuration: ConfigurationRecord,
        retriever: RecordingRetriever,
        answer: Answerer,
    ) -> tuple[CaseResultRecord, CaseScore | None]:
        principal = self.find_principal(case.user_id)
        if principal is None:
            return CaseResultRecord(case.id, error="unknown_user"), None
        retriever.hits = []
        started = self.clock()
        try:
            response = answer(
                principal,
                AskRequest(
                    question=case.question,
                    top_k=configuration.top_k,
                    mode=configuration.answer_mode,
                ),
            )
        except AnswerModelUnavailable:
            raise
        except Exception as exc:  # one failing case must not hide the others
            logger.warning("Evaluation case %s failed (%s)", case.id, type(exc).__name__)
            latency = round((self.clock() - started) * 1000)
            return CaseResultRecord(
                case.id, latency_ms=max(latency, 0), error=type(exc).__name__
            ), None
        latency = max(round((self.clock() - started) * 1000), 0)
        retrieved = tuple(hit.chunk_id for hit in retriever.hits)
        cited = tuple(dict.fromkeys(citation.chunk_id for citation in response.citations))
        abstained = response.answer == ABSTAIN or not cited
        score = score_case(
            case, retrieved, cited, abstained, self.readable_chunks(principal), configuration.top_k
        )
        return (
            CaseResultRecord(
                case_id=case.id,
                retrieved_chunk_ids=retrieved,
                answer_citation_chunk_ids=cited,
                latency_ms=latency,
                metrics=score.metrics(),
                access_violation_chunk_ids=score.access_violation_chunk_ids,
                abstained=abstained,
            ),
            score,
        )
