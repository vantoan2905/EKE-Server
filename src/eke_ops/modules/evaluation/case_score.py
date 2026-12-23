from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from .answer_metrics import answer_f1, citations_valid, faithfulness, key_fact_recall
from .evaluation_case_spec import EvaluationCaseSpec
from .metrics import citation_precision, citation_recall, ndcg_at_k, recall_at_k, reciprocal_rank


@dataclass(frozen=True)
class CaseScore:
    case_id: str
    recall_at_k: float | None
    mrr: float | None
    ndcg_at_k: float | None
    citation_precision: float | None
    citation_recall: float | None
    abstention_correct: bool
    access_violation_chunk_ids: tuple[str, ...] = field(default_factory=tuple)
    evidence_recall: float | None = None
    answer_f1: float | None = None
    key_fact_recall: float | None = None
    faithfulness: float | None = None
    citations_valid: bool = True

    def metrics(self) -> dict[str, float | bool | None]:
        return {
            "recall_at_k": self.recall_at_k,
            "mrr": self.mrr,
            "ndcg_at_k": self.ndcg_at_k,
            "citation_precision": self.citation_precision,
            "citation_recall": self.citation_recall,
            "abstention_correct": self.abstention_correct,
            "evidence_recall": self.evidence_recall,
            "answer_f1": self.answer_f1,
            "key_fact_recall": self.key_fact_recall,
            "faithfulness": self.faithfulness,
            "citations_valid": self.citations_valid,
        }


def score_case(
    case: EvaluationCaseSpec,
    retrieved: Sequence[str],
    cited: Sequence[str],
    abstained: bool,
    readable: Collection[str],
    k: int,
    answer: str = "",
    cited_texts: Sequence[str] = (),
) -> CaseScore:
    """Score one case; any retrieved or cited chunk outside `readable` is a violation.

    Ranking metrics use the first `k` retrieved chunks. `evidence_recall` uses all
    of them, which matters for agents that search more than once.
    """
    relevant = case.authorized_relevant_chunk_ids
    violations = tuple(
        dict.fromkeys(chunk_id for chunk_id in (*retrieved, *cited) if chunk_id not in readable)
    )
    return CaseScore(
        case_id=case.id,
        recall_at_k=recall_at_k(retrieved, relevant, k),
        mrr=reciprocal_rank(retrieved, relevant, k),
        ndcg_at_k=ndcg_at_k(retrieved, relevant, k),
        citation_precision=citation_precision(cited, case.expected_citation_chunk_ids),
        citation_recall=citation_recall(cited, case.expected_citation_chunk_ids),
        abstention_correct=abstained == (not case.expected_citation_chunk_ids),
        access_violation_chunk_ids=violations,
        evidence_recall=recall_at_k(retrieved, relevant, len(retrieved) or 1),
        answer_f1=None if abstained else answer_f1(answer, case.expected_answer),
        key_fact_recall=None if abstained else key_fact_recall(answer, case.expected_answer),
        faithfulness=None if abstained else faithfulness(answer, cited_texts),
        citations_valid=citations_valid(cited, retrieved),
    )
