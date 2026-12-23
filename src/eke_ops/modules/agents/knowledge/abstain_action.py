from dataclasses import dataclass


@dataclass(frozen=True)
class Abstain:
    reason: str = "insufficient_evidence"
