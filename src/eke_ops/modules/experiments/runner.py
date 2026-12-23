"""Run every case of an experiment's dataset with one configuration."""

import logging
import math
import time
from collections.abc import Callable, Mapping
from uuid import uuid4

from langchain_core.callbacks import get_usage_metadata_callback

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
from .run_failed import RunFailed
from .run_record import RunRecord

Answerer = Callable[[Principal, AskRequest], AskResponse]
# Builds the answer pipeline for a configuration's options over a recording retriever.
AnswererFactory = Callable[[Retriever, dict], Answerer]
# Prices in USD per million tokens, by model name: {"model": {"input": 0.1, "output": 0.4}}.
Prices = Mapping[str, Mapping[str, float]]

logger = logging.getLogger(__name__)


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
        describe_answerer: Callable[[dict], dict] | None = None,
        prices: Prices | None = None,
    ) -> None:
        self.store = store
        self.find_principal = find_principal
        self.readable_chunks = readable_chunks
        self.retrievers = retrievers
        self.answerer = answerer
        self.code_version = code_version
        self.clock = clock
        self.describe_answerer = describe_answerer or (lambda options: {})
        self.prices = prices or {}

    def prepare(
        self,
        experiment: ExperimentRecord,
        configuration: ConfigurationRecord,
        requested_by: str | None = None,
        status: str = "running",
    ) -> RunRecord:
        """Store a run with its snapshot; `queued` runs wait for a worker."""
        dataset = self.store.load_dataset(experiment.dataset_id)
        return self.store.start_run(
            RunRecord(
                id=f"run-{uuid4().hex[:16]}",
                experiment_id=experiment.id,
                configuration_id=configuration.id,
                status=status,
                evaluator_version=EVALUATOR_VERSION,
                dataset_version=experiment.dataset_version,
                dataset_checksum=dataset.checksum if dataset else "",
                configuration={
                    **configuration.snapshot(),
                    "answer": self.describe_answerer(configuration.options),
                },
                code_version=self.code_version(),
                created_by_user_id=requested_by,
            )
        )

    def run(
        self,
        experiment: ExperimentRecord,
        configuration: ConfigurationRecord,
        requested_by: str | None = None,
    ) -> RunRecord:
        return self.execute(self.prepare(experiment, configuration, requested_by), experiment)

    def execute(self, run: RunRecord, experiment: ExperimentRecord) -> RunRecord:
        """Evaluate every case of a prepared run and store its results."""
        dataset = self.store.load_dataset(experiment.dataset_id)
        configuration = experiment.configuration(run.configuration_id)
        results: list[CaseResultRecord] = []
        try:
            if dataset is None:
                raise RunFailed("dataset_not_found")
            if configuration is None:
                raise RunFailed("configuration_not_found")
            if run.dataset_checksum and dataset.checksum != run.dataset_checksum:
                raise RunFailed("dataset_changed")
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
            answer = self.answerer(retriever, configuration.options)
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
            metrics.update(self._usage_summary(results))
            status = "succeeded" if errors == 0 else "failed"
            error = None if errors == 0 else "case_errors"
        except RunFailed as exc:
            status, metrics, error = "failed", exc.metrics, exc.error
        except AnswerModelUnavailable as exc:
            status, metrics, error = "failed", {}, f"answer_model_unavailable:{exc}"
        return self.store.finish_run(run.id, status, metrics, error, results, run.attempts)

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
        retriever.reset()
        started = self.clock()
        try:
            with get_usage_metadata_callback() as usage:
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
            case,
            retrieved,
            cited,
            abstained,
            self.readable_chunks(principal),
            configuration.top_k,
            response.answer,
            [citation.quote for citation in response.citations],
        )
        input_tokens = sum(item.get("input_tokens", 0) for item in usage.usage_metadata.values())
        output_tokens = sum(item.get("output_tokens", 0) for item in usage.usage_metadata.values())
        return (
            CaseResultRecord(
                case_id=case.id,
                retrieved_chunk_ids=retrieved,
                answer_citation_chunk_ids=cited,
                latency_ms=latency,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                metrics={**score.metrics(), "cost_usd": self._cost(usage.usage_metadata)},
                access_violation_chunk_ids=score.access_violation_chunk_ids,
                abstained=abstained,
            ),
            score,
        )

    def _cost(self, usage: Mapping[str, Mapping[str, int]]) -> float | None:
        """Estimate cost from configured prices; None when a used model has no price."""
        if not usage:
            return 0.0
        total = 0.0
        for model, counts in usage.items():
            price = self.prices.get(model)
            if price is None:
                return None
            total += counts.get("input_tokens", 0) * price.get("input", 0) / 1_000_000
            total += counts.get("output_tokens", 0) * price.get("output", 0) / 1_000_000
        return round(total, 6)

    @staticmethod
    def _usage_summary(results: list[CaseResultRecord]) -> dict:
        latencies = sorted(item.latency_ms for item in results if item.error is None)
        costs = [item.metrics.get("cost_usd") for item in results if item.error is None]
        return {
            "latency_ms_mean": round(sum(latencies) / len(latencies), 1) if latencies else None,
            "latency_ms_p95": (
                latencies[max(math.ceil(0.95 * len(latencies)) - 1, 0)] if latencies else None
            ),
            "input_tokens": sum(item.input_tokens for item in results),
            "output_tokens": sum(item.output_tokens for item in results),
            "cost_usd": (
                round(sum(costs), 6) if costs and all(c is not None for c in costs) else None
            ),
        }
