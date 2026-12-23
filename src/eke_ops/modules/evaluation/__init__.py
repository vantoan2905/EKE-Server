"""Retrieval and citation metrics computed against each user's authorized evidence."""

from .case_score import CaseScore, score_case
from .dataset import DatasetSnapshot
from .dataset_issue import DatasetIssue
from .evaluation_case_spec import EvaluationCaseSpec
from .metrics import citation_precision, citation_recall, ndcg_at_k, recall_at_k, reciprocal_rank
from .run_summary import summarize
from .validation import validate_dataset

# rag-2 adds answer, faithfulness, citation-validity, usage and latency metrics.
EVALUATOR_VERSION = "rag-2"

__all__ = [
    "EVALUATOR_VERSION",
    "CaseScore",
    "DatasetIssue",
    "DatasetSnapshot",
    "EvaluationCaseSpec",
    "citation_precision",
    "citation_recall",
    "ndcg_at_k",
    "recall_at_k",
    "reciprocal_rank",
    "score_case",
    "summarize",
    "validate_dataset",
]
