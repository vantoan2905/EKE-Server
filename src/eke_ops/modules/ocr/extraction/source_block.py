from dataclasses import dataclass


@dataclass(frozen=True)
class SourceBlock:
    id: str
    start: int
    text: str
