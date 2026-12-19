from pydantic import Field

from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation

from .document_field import DocumentField
from .version_summary import VersionSummary


class VersionDetail(VersionSummary):
    document_id: str
    markdown: str
    raw_markdown: str
    source_locations: list[OCRSourceLocation] = Field(default_factory=list)
    raw_source_locations: list[OCRSourceLocation] = Field(default_factory=list)
    fields: list[DocumentField] = Field(default_factory=list)
    image_urls: dict[str, str] = Field(default_factory=dict)
    pages: int
    engine: str
    is_mock: bool
    filename: str | None
    media_type: str | None
    job_id: str | None
    job_error: str | None
    can_write: bool = False
