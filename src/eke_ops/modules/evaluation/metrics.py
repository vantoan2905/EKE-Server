"""Ranking and citation metrics with binary relevance.

Each function returns None when the metric is undefined for the case, for example
recall when the user may read no relevant evidence. Summaries skip None values.
"""

import math
from collections.abc import Collection, Sequence


def recall_at_k(retrieved: Sequence[str], relevant: Collection[str], k: int) -> float | None:
    if not relevant:
        return None
    return len(set(retrieved[:k]) & set(relevant)) / len(set(relevant))


def reciprocal_rank(retrieved: Sequence[str], relevant: Collection[str], k: int) -> float | None:
    if not relevant:
        return None
    for rank, chunk_id in enumerate(retrieved[:k], start=1):
        if chunk_id in relevant:
            return 1 / rank
    return 0.0


def ndcg_at_k(retrieved: Sequence[str], relevant: Collection[str], k: int) -> float | None:
    if not relevant:
        return None
    gains = set(relevant)
    seen: set[str] = set()
    dcg = 0.0
    for index, chunk_id in enumerate(retrieved[:k]):
        if chunk_id in gains and chunk_id not in seen:
            dcg += 1 / math.log2(index + 2)
        seen.add(chunk_id)
    ideal = sum(1 / math.log2(index + 2) for index in range(min(len(gains), k)))
    return dcg / ideal


def citation_precision(cited: Collection[str], expected: Collection[str]) -> float | None:
    if not cited:
        return None
    return len(set(cited) & set(expected)) / len(set(cited))


def citation_recall(cited: Collection[str], expected: Collection[str]) -> float | None:
    if not expected:
        return None
    return len(set(cited) & set(expected)) / len(set(expected))
