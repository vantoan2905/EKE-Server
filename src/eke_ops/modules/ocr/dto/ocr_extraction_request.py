from pydantic import BaseModel, Field, field_validator

MAX_EXTRACTION_CHARS = 32_000


class OCRExtractionRequest(BaseModel):
    markdown: str = Field(min_length=1, max_length=MAX_EXTRACTION_CHARS)

    @field_validator("markdown")
    @classmethod
    def validate_markdown(cls, markdown: str) -> str:
        if not markdown.strip():
            raise ValueError("Markdown must contain text")
        try:
            markdown.encode("utf-8")
        except UnicodeError as exc:
            raise ValueError("Markdown must be valid Unicode") from exc
        return markdown
