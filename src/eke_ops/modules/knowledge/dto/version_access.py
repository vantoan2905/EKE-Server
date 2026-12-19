from dataclasses import dataclass

from .version_summary import VersionSummary


@dataclass(frozen=True)
class VersionAccess:
    summary: VersionSummary
    document_id: str
    classification: str
    departments: tuple[str, ...]
    projects: tuple[str, ...]
