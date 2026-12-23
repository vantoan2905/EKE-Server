import math

import pytest

from eke_ops.modules.evaluation import (
    DatasetSnapshot,
    EvaluationCaseSpec,
    citation_precision,
    citation_recall,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
    score_case,
    summarize,
    validate_dataset,
)
from eke_ops.modules.identity.policy import Principal


def case(relevant=("a",), cited=None, user="u1", case_id="c1"):
    return EvaluationCaseSpec(
        case_id, user, "Question?", tuple(relevant), "Answer", tuple(cited or relevant)
    )


def test_ranking_metrics_use_only_the_top_k():
    assert recall_at_k(["x", "a", "b"], {"a", "b"}, 2) == 0.5
    assert reciprocal_rank(["x", "a"], {"a"}, 2) == 0.5
    assert reciprocal_rank(["x", "y", "a"], {"a"}, 2) == 0.0
    assert ndcg_at_k(["a", "x"], {"a"}, 2) == 1.0
    assert ndcg_at_k(["x", "a"], {"a"}, 2) == pytest.approx(1 / math.log2(3))


def test_metrics_are_undefined_without_relevant_or_cited_evidence():
    assert recall_at_k(["a"], set(), 3) is None
    assert reciprocal_rank([], set(), 3) is None
    assert ndcg_at_k([], (), 3) is None
    assert citation_precision([], ["a"]) is None
    assert citation_recall(["a"], []) is None
    assert citation_precision(["a", "x"], ["a"]) == 0.5
    assert citation_recall(["a"], ["a", "b"]) == 0.5


def test_ndcg_ignores_duplicate_hits():
    assert ndcg_at_k(["a", "a"], {"a", "b"}, 2) == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_score_flags_retrieved_and_cited_chunks_outside_the_readable_set():
    score = score_case(case(), ["a", "secret"], ["a", "other"], False, {"a"}, 3)
    assert score.access_violation_chunk_ids == ("secret", "other")
    assert score.recall_at_k == 1.0
    assert score.abstention_correct


def test_abstention_is_correct_only_when_no_citation_is_expected():
    assert score_case(case((), ()), [], [], True, set(), 3).abstention_correct
    assert not score_case(case(), [], [], True, {"a"}, 3).abstention_correct


def test_summary_averages_defined_values_and_counts_violations():
    scores = [
        score_case(case(), ["a"], ["a"], False, {"a"}, 3),
        score_case(case((), (), case_id="c2"), ["leak"], [], True, set(), 3),
    ]
    summary = summarize(scores, errors=1)
    assert summary["cases"] == 3
    assert summary["errors"] == 1
    assert summary["recall_at_k"] == 1.0
    assert summary["abstention_accuracy"] == 1.0
    assert summary["access_violations"] == 1
    assert summary["cases_with_access_violations"] == 1


def test_dataset_validation_reports_unreadable_evidence_and_unknown_users():
    principal = Principal("u1", "org", "Employee", frozenset(), frozenset())
    dataset = DatasetSnapshot(
        "d",
        1,
        "org",
        (
            case(("a", "hidden"), ("a",)),
            case(("a",), ("b",), case_id="c2"),
            case(user="missing", case_id="c3"),
            case((), (), user="u1", case_id="c4"),
        ),
    )
    issues = validate_dataset(dataset, {"u1": principal}.get, lambda _: frozenset({"a"}))
    assert [(i.case_id, i.code, i.chunk_ids) for i in issues] == [
        ("c1", "evidence_not_authorized", ("hidden",)),
        ("c2", "citation_not_in_evidence", ("b",)),
        ("c3", "unknown_user", ()),
    ]


def test_dataset_checksum_changes_when_a_case_changes():
    first = DatasetSnapshot("d", 1, "org", (case(),))
    assert first.checksum == DatasetSnapshot("d", 1, "org", (case(),)).checksum
    assert first.checksum != DatasetSnapshot("d", 1, "org", (case(("b",)),)).checksum
