from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetIssue:
    case_id: str
    code: str
    chunk_ids: tuple[str, ...] = ()
