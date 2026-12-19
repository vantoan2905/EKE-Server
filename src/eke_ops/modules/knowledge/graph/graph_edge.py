from pydantic import BaseModel, Field

from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRSourceLocation


class GraphEdge(BaseModel):
    source: str
    target: str
    relationship: str
    document_id: str
    version_id: str | None
    evidence: str
    source_locations: list[OCRSourceLocation] = Field(default_factory=list)
