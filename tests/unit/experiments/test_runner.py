from dataclasses import replace
from itertools import count

import pytest

from eke_ops.modules.chatbot.answer import ExtractiveAnswer
from eke_ops.modules.evaluation import DatasetSnapshot, EvaluationCaseSpec
from eke_ops.modules.experiments import ExperimentNotFound, ExperimentRunner, ExperimentService
from eke_ops.modules.experiments.configuration_record import ConfigurationRecord
from eke_ops.modules.experiments.experiment_record import ExperimentRecord
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.retrieval.ports import SearchHit

USERS = {
    "eng": Principal("eng", "org", "Employee", frozenset({"engineering"}), frozenset()),
    "admin": Principal("admin", "org", "Organization Admin", frozenset(), frozenset()),
    "stranger": Principal("stranger", "other", "Organization Admin", frozenset(), frozenset()),
}
READABLE = {"eng": frozenset({"release", "overview"})}
CASES = (
    EvaluationCaseSpec("c1", "eng", "Release date?", ("release",), "15 March", ("release",)),
    EvaluationCaseSpec("c2", "eng", "Budget?", (), "Not available", ()),
)


class MemoryStore:
    def __init__(self, dataset=None):
        self.dataset = dataset or DatasetSnapshot("ds", 1, "org", CASES)
        self.experiments = {}
        self.runs = {}
        self.results = {}

    def load_dataset(self, dataset_id):
        return self.dataset if dataset_id == self.dataset.id else None

    def get_experiment(self, experiment_id):
        return self.experiments.get(experiment_id)

    def list_experiments(self, organization_id):
        return [e for e in self.experiments.values() if e.organization_id == organization_id]

    def create_experiment(self, experiment, created_by_user_id):
        self.experiments[experiment.id] = experiment
        return experiment

    def start_run(self, run):
        self.runs[run.id] = run
        return run

    def finish_run(self, run_id, status, metrics, error, results, attempts=None):
        if attempts is not None and self.runs[run_id].attempts != attempts:
            return self.runs[run_id]
        self.runs[run_id] = replace(self.runs[run_id], status=status, metrics=metrics, error=error)
        self.results[run_id] = list(results)
        return self.runs[run_id]

    def claim_run(self):
        for run in self.runs.values():
            if run.status == "queued":
                claimed = replace(run, status="running", attempts=run.attempts + 1)
                self.runs[run.id] = claimed
                return claimed
        return None

    def get_run(self, run_id):
        return self.runs.get(run_id)

    def list_runs(self, experiment_id):
        return [r for r in self.runs.values() if r.experiment_id == experiment_id]

    def list_results(self, run_id):
        return self.results.get(run_id, [])


class FakeRetriever:
    """Return fixed hits for questions mentioning a keyword; optionally leak a chunk."""

    def __init__(self, leak=None, fail_on=None):
        self.leak = leak
        self.fail_on = fail_on

    def search(self, request):
        if self.fail_on and self.fail_on in request.query:
            raise RuntimeError("index offline")
        hits = []
        if "Release" in request.query:
            hits.append(SearchHit("release", "doc", "Release", 1, "15 March", 1.0))
        if self.leak:
            hits.append(SearchHit(self.leak, "secret-doc", "Budget", 1, "USD 1", 0.5))
        return hits[: request.top_k]


EXPERIMENT = ExperimentRecord(
    "exp",
    "Demo",
    "org",
    "ds",
    1,
    (
        ConfigurationRecord("keyword", "keyword", 3),
        ConfigurationRecord("dense", "dense", 3),
        ConfigurationRecord("llm", "keyword", 3, {"answer_mode": "openai"}),
    ),
)


def runner(store, retriever):
    ticks = count()
    return ExperimentRunner(
        store,
        USERS.get,
        lambda principal: READABLE.get(principal.user_id, frozenset()),
        {"keyword": lambda options: retriever},
        lambda retriever, options: ExtractiveAnswer(
            retriever, default_mode=options.get("answer_mode", "extractive")
        ),
        lambda: "test",
        clock=lambda: next(ticks) / 1000,
    )


def test_run_scores_cases_and_records_snapshot():
    store = MemoryStore()
    run = runner(store, FakeRetriever()).run(EXPERIMENT, EXPERIMENT.configurations[0], "admin")
    assert run.status == "succeeded"
    assert run.dataset_checksum == store.dataset.checksum
    assert run.configuration == {
        "id": "keyword",
        "retriever": "keyword",
        "top_k": 3,
        "options": {},
        "answer": {},
    }
    assert run.metrics["recall_at_k"] == 1.0
    assert run.metrics["access_violations"] == 0
    first, second = store.results[run.id]
    assert first.retrieved_chunk_ids == ("release",)
    assert first.answer_citation_chunk_ids == ("release",)
    assert first.latency_ms == 1
    assert second.abstained and second.metrics["abstention_correct"]


def test_run_reports_a_retriever_that_returns_forbidden_chunks():
    store = MemoryStore()
    run = runner(store, FakeRetriever(leak="budget")).run(EXPERIMENT, EXPERIMENT.configurations[0])
    assert run.metrics["access_violations"] == 2
    assert run.metrics["cases_with_access_violations"] == 2
    assert all(r.access_violation_chunk_ids == ("budget",) for r in store.results[run.id])


def test_unavailable_retriever_and_answer_model_fail_the_run():
    store = MemoryStore()
    dense = runner(store, FakeRetriever()).run(EXPERIMENT, EXPERIMENT.configurations[1])
    assert (dense.status, dense.error) == ("failed", "retriever_unavailable:dense")
    llm = runner(store, FakeRetriever()).run(EXPERIMENT, EXPERIMENT.configurations[2])
    assert llm.status == "failed" and llm.error.startswith("answer_model_unavailable")


def test_case_errors_are_recorded_without_stopping_the_run():
    store = MemoryStore()
    run = runner(store, FakeRetriever(fail_on="Budget")).run(
        EXPERIMENT, EXPERIMENT.configurations[0]
    )
    assert (run.status, run.error) == ("failed", "case_errors")
    assert run.metrics["errors"] == 1 and run.metrics["recall_at_k"] == 1.0
    assert store.results[run.id][1].error == "RuntimeError"


def test_invalid_or_changed_datasets_fail_before_retrieval():
    leaking = EvaluationCaseSpec("c3", "eng", "Q?", ("budget",), "A", ("budget",))
    store = MemoryStore(DatasetSnapshot("ds", 1, "org", (*CASES, leaking)))
    run = runner(store, FakeRetriever()).run(EXPERIMENT, EXPERIMENT.configurations[0])
    assert run.error == "dataset_invalid"
    assert run.metrics["dataset_issues"][0]["code"] == "evidence_not_authorized"
    assert store.results[run.id] == []

    store = MemoryStore(DatasetSnapshot("ds", 2, "org", CASES))
    run = runner(store, FakeRetriever()).run(EXPERIMENT, EXPERIMENT.configurations[0])
    assert run.error == "dataset_version_mismatch"


def service(store):
    audit = []
    svc = ExperimentService(
        store,
        runner(store, FakeRetriever()),
        lambda *args: audit.append(args),
        USERS.get,
        lambda principal: READABLE.get(principal.user_id, frozenset()),
    )
    return svc, audit


def test_service_requires_experiment_permission_and_audits():
    store = MemoryStore()
    svc, audit = service(store)
    with pytest.raises(AuthorizationDenied):
        svc.list_experiments(USERS["eng"])
    assert audit[-1][1:] == ("experiment:run", "experiment", None, False, "role_denied")

    experiment = svc.create_experiment(
        USERS["admin"], "Mine", "ds", [ConfigurationRecord("", "keyword", 2)]
    )
    assert experiment.configurations[0].id == f"{experiment.id}-rag-keyword-k2-extractive"
    run = svc.start_run(USERS["admin"], experiment.id, experiment.configurations[0].id)
    assert audit[-1][2:] == ("experiment_run", run.id, True, "succeeded")


def test_service_hides_other_tenants_experiments_and_runs():
    store = MemoryStore()
    store.experiments["exp"] = EXPERIMENT
    svc, audit = service(store)
    run = svc.start_run(USERS["admin"], "exp", "keyword")
    for operation in (
        lambda: svc.get_experiment(USERS["stranger"], "exp"),
        lambda: svc.get_run(USERS["stranger"], run.id),
        lambda: svc.list_results(USERS["stranger"], run.id),
        lambda: svc.validate_dataset(USERS["stranger"], "ds"),
    ):
        with pytest.raises(ExperimentNotFound):
            operation()
    assert audit[-1][4:] == (False, "tenant_denied")
    with pytest.raises(ExperimentNotFound):
        svc.get_run(USERS["admin"], "missing")


def test_run_records_model_usage_and_cost():
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage

    from eke_ops.modules.agents.rag.generation import chat_model_generator

    reply = AIMessage(
        content="15 March [S1]",
        response_metadata={"model_name": "fake-model"},
        usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
    )
    model = FakeMessagesListChatModel(responses=[reply] * 4)
    store = MemoryStore()
    ticks = count()
    llm_runner = ExperimentRunner(
        store,
        USERS.get,
        lambda principal: READABLE.get(principal.user_id, frozenset()),
        {"keyword": lambda options: FakeRetriever()},
        lambda retriever, options: ExtractiveAnswer(
            retriever, openai_generator=chat_model_generator(model), default_mode="openai"
        ),
        lambda: "test",
        clock=lambda: next(ticks) / 1000,
        describe_answerer=lambda options: {"pipeline": "rag", "model": "fake-model"},
        prices={"fake-model": {"input": 1.0, "output": 10.0}},
    )
    run = llm_runner.run(EXPERIMENT, EXPERIMENT.configurations[2])
    assert run.status == "succeeded", run.error
    assert run.configuration["answer"] == {"pipeline": "rag", "model": "fake-model"}
    first = store.results[run.id][0]
    assert (first.input_tokens, first.output_tokens) == (100, 10)
    assert first.metrics["cost_usd"] == 0.0002
    assert run.metrics["input_tokens"] == 100  # the second case abstains without a model call
    assert run.metrics["cost_usd"] == 0.0002
    assert run.metrics["latency_ms_mean"] == 1.0


def test_background_runs_wait_for_the_worker():
    store = MemoryStore()
    store.experiments["exp"] = EXPERIMENT
    svc, audit = service(store)
    queued = svc.start_run(USERS["admin"], "exp", "keyword", background=True)
    assert queued.status == "queued" and store.results.get(queued.id) is None
    assert audit[-1][2:] == ("experiment_run", queued.id, True, "queued")
    assert svc.process_next() is True
    done = store.runs[queued.id]
    assert (done.status, done.attempts) == ("succeeded", 1)
    assert len(store.results[queued.id]) == 2
    assert svc.process_next() is False


def test_a_background_run_fails_when_its_dataset_changed_after_queueing():
    store = MemoryStore()
    store.experiments["exp"] = EXPERIMENT
    svc, _ = service(store)
    queued = svc.start_run(USERS["admin"], "exp", "keyword", background=True)
    store.dataset = DatasetSnapshot("ds", 1, "org", CASES[:1])
    svc.process_next()
    assert (store.runs[queued.id].status, store.runs[queued.id].error) == (
        "failed",
        "dataset_changed",
    )


def test_a_stale_attempt_does_not_overwrite_a_newer_one():
    store = MemoryStore()
    store.experiments["exp"] = EXPERIMENT
    svc, _ = service(store)
    queued = svc.start_run(USERS["admin"], "exp", "keyword", background=True)
    stale = store.claim_run()
    store.runs[queued.id] = replace(stale, status="queued")
    svc.process_next()
    runner(store, FakeRetriever(leak="budget")).execute(stale, EXPERIMENT)
    assert store.runs[queued.id].metrics["access_violations"] == 0
