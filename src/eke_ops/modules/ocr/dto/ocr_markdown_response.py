from pydantic import BaseModel


class OCRMarkdownResponse(BaseModel):
    """Recognized document as Markdown, ready to show and edit in the UI."""

    markdown: str
    filename: str
    media_type: str
    pages: int
    engine: str
    is_mock: bool
