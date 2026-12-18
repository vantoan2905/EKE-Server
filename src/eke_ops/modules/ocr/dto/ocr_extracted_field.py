from pydantic import BaseModel


class OCRExtractedField(BaseModel):
    """A proposed field and the exact UTF-16 range of its value in Markdown."""

    name: str
    value: str
    evidence: str
    start: int
    end: int
