"""Split compound questions into searchable parts without a model."""

import re
from dataclasses import dataclass

from eke_ops.modules.retrieval.text import content_words

CLAUSE = re.compile(
    r"\s*(?:,\s*and|;|\?|\band\b)\s+"
    r"(?=(?:what|when|where|who|which|how|is|are|does|do|did|can|why)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class QuestionPart:
    text: str
    query: str
    focus: tuple[str, ...]


def split_question(question: str) -> list[QuestionPart]:
    """Return one part per clause; names from the whole question fill in pronouns.

    "When is the Atlas release, and what is its budget?" yields a second part
    searched as "what is its budget Atlas", focused on the word "budget".
    """
    clauses = [part.strip(" ,;?") for part in CLAUSE.split(question) if part.strip(" ,;?")]
    names = [
        word
        for index, word in enumerate(re.findall(r"\b\w+\b", question))
        if index and word[0].isupper()
    ]
    parts = []
    for clause in clauses:
        missing = [name for name in dict.fromkeys(names) if name.lower() not in clause.lower()]
        parts.append(
            QuestionPart(clause, " ".join([clause, *missing]), tuple(content_words(clause)))
        )
    return parts or [QuestionPart(question, question, tuple(content_words(question)))]


def _matches(word: str, vocabulary: set[str]) -> bool:
    if word in vocabulary:
        return True
    return len(word) >= 4 and any(
        len(other) >= 4 and (other.startswith(word) or word.startswith(other))
        for other in vocabulary
    )


def support(focus: tuple[str, ...], text: str) -> float:
    """Fraction of the focus words that appear in `text`, allowing simple suffixes."""
    if not focus:
        return 0.0
    vocabulary = set(content_words(text))
    return sum(_matches(word, vocabulary) for word in focus) / len(focus)


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
