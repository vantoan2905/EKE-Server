from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentInput:
    filename: str
    media_type: str
    data: bytes
    sha256: str
