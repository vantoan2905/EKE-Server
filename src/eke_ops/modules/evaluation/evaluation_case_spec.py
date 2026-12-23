from dataclasses import dataclass


@dataclass(frozen=True)
class EvaluationCaseSpec:
    id: str
    user_id: str
    question: str
    authorized_relevant_chunk_ids: tuple[str, ...]
    expected_answer: str
    expected_citation_chunk_ids: tuple[str, ...]
