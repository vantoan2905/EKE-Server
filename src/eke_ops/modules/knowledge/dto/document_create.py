from typing import Literal

from pydantic import Field

from .document_metadata import DocumentMetadata


class DocumentCreate(DocumentMetadata):
    workspace_id: str = Field(min_length=1, max_length=255)
    classification: Literal["internal", "confidential"] = "internal"
    departments: list[str] = Field(default_factory=list, max_length=100)
    projects: list[str] = Field(default_factory=list, max_length=100)
    engine: str | None = None
    extract_fields: bool = False
    ocr_run_id: str | None = None
    review_markdown: str | None = Field(default=None, max_length=500_000)
