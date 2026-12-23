"""Actions a planner can choose. Only these two tools exist; no user or tenant arguments."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Search:
    query: str


@dataclass(frozen=True)
class ReadDocument:
    document_id: str


@dataclass(frozen=True)
class Answer:
    text: str


@dataclass(frozen=True)
class Abstain:
    reason: str = "insufficient_evidence"


@dataclass(frozen=True)
class Invalid:
    """The planner produced output that is not a valid action."""

    reason: str


Action = Search | ReadDocument | Answer | Abstain | Invalid
