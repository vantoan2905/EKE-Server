from dataclasses import dataclass


@dataclass(frozen=True)
class ReadDocument:
    document_id: str
