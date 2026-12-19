from .document_summary import DocumentSummary


class LibraryDocument(DocumentSummary):
    workspace_id: str
    document_type: str
    tags: list[str]
    current_version_id: str | None
    latest_version_id: str | None = None
    latest_status: str | None = None
    can_write: bool = False
    can_manage_access: bool = False
