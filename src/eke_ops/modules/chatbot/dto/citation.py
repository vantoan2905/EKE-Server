from pydantic import BaseModel, Field

from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    version: int
    score: float
    version_id: str | None = None
    quote: str = ""
    source_locations: list[OCRSourceLocation] = Field(default_factory=list)
    reference: str | None = None
