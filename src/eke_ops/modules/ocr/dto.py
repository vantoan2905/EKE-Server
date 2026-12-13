"""OCR response schema shared by the service and HTTP controller."""
from typing import Any
from pydantic import BaseModel


class OCRRegion(BaseModel):
    text: str
    confidence: float | None
    polygon: list[tuple[float, float]]


class OCRResponse(BaseModel):
    provider: str
    text: str
    regions: list[OCRRegion]
    metadata: dict[str, Any]
