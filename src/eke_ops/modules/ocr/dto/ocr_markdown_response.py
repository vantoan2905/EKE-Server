from pydantic import BaseModel, Field


class OCRSourceLocation(BaseModel):
    """UTF-16 Markdown range and normalized PDF rectangle."""

    start: int
    end: int
    page: int
    bbox: tuple[float, float, float, float]


class OCRMarkdownResponse(BaseModel):
    """Recognized document as Markdown, ready to show and edit in the UI."""

    markdown: str
    filename: str
    media_type: str
    pages: int
    engine: str
    is_mock: bool
    image_urls: dict[str, str] = Field(default_factory=dict)
    source_locations: tuple[OCRSourceLocation, ...] = ()
    ocr_run_id: str | None = None
