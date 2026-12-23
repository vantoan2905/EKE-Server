from collections.abc import Iterable

from .case_score import CaseScore

AVERAGED = (
    "recall_at_k",
    "mrr",
    "ndcg_at_k",
    "citation_precision",
    "citation_recall",
    "evidence_recall",
    "answer_f1",
    "key_fact_recall",
    "faithfulness",
)


def summarize(scores: Iterable[CaseScore], errors: int = 0) -> dict[str, float | int | None]:
    """Average each metric over the cases where it is defined."""
    scores = list(scores)
    summary: dict[str, float | int | None] = {"cases": len(scores) + errors, "errors": errors}
    for name in AVERAGED:
        values = [value for score in scores if (value := getattr(score, name)) is not None]
        summary[name] = round(sum(values) / len(values), 4) if values else None
    summary["abstention_accuracy"] = (
        round(sum(score.abstention_correct for score in scores) / len(scores), 4)
        if scores
        else None
    )
    summary["invalid_citation_cases"] = sum(not score.citations_valid for score in scores)
    summary["access_violations"] = sum(len(score.access_violation_chunk_ids) for score in scores)
    summary["cases_with_access_violations"] = sum(
        bool(score.access_violation_chunk_ids) for score in scores
    )
    return summary
