"""Lexical answer checks that need no model.

They are deterministic proxies: token F1 and key facts approximate correctness,
and sentence support approximates faithfulness. Use a model judge on top of them
for paraphrased answers.
"""

import re
from collections import Counter
from collections.abc import Collection, Sequence

from eke_ops.modules.retrieval.text import STOP_WORDS

REFERENCE = re.compile(r"\[[^\[\]]+\]")
# Sentences in which the system reports missing evidence make no factual claim.
NO_CLAIM = re.compile(
    r"no authorized evidence|not available|cannot answer|don't have enough|not enough", re.I
)
MONTHS = (
    "january february march april may june july august september october november december"
).split()


def _tokens(text: str) -> list[str]:
    words = re.findall(r"\w+", REFERENCE.sub(" ", text.lower().replace(",", "")))
    return [word for word in words if word not in STOP_WORDS]


def answer_f1(answer: str, expected: str) -> float | None:
    """Token F1 between answer and reference, ignoring stop words and citations."""
    expected_tokens = Counter(_tokens(expected))
    if not expected_tokens:
        return None
    answer_tokens = Counter(_tokens(answer))
    overlap = sum((answer_tokens & expected_tokens).values())
    if not overlap:
        return 0.0
    precision = overlap / sum(answer_tokens.values())
    recall = overlap / sum(expected_tokens.values())
    return 2 * precision * recall / (precision + recall)


def key_facts(text: str) -> set[str]:
    """Numbers, times and month names, which carry most facts in short answers."""
    tokens = re.findall(r"\d[\d:.]*|\w+", REFERENCE.sub(" ", text.lower().replace(",", "")))
    return {token.rstrip(".") for token in tokens if token[0].isdigit() or token in MONTHS}


def key_fact_recall(answer: str, expected: str) -> float | None:
    facts = key_facts(expected)
    if not facts:
        return None
    return len(facts & key_facts(answer)) / len(facts)


def faithfulness(answer: str, cited_texts: Sequence[str], threshold: float = 0.8) -> float | None:
    """Fraction of claim sentences whose content words mostly appear in the cited text."""
    support = set(_tokens(" ".join(cited_texts)))
    claims = [
        sentence
        for sentence in re.split(r"(?<=[.!?])\s+", REFERENCE.sub("", answer))
        if _tokens(sentence) and not NO_CLAIM.search(sentence)
    ]
    if not claims:
        return None
    supported = sum(
        sum(token in support for token in _tokens(sentence)) / len(_tokens(sentence)) >= threshold
        for sentence in claims
    )
    return supported / len(claims)


def citations_valid(cited: Collection[str], evidence: Collection[str]) -> bool:
    """Every cited chunk must be evidence the run actually retrieved or read."""
    return set(cited) <= set(evidence)
