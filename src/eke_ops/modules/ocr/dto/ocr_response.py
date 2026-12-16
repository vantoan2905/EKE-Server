from typing import Any

from pydantic import BaseModel

from .ocr_region import OCRRegion


class OCRResponse(BaseModel):
    provider: str
    markdown: str = ""
    text: str
    regions: list[OCRRegion]
    metadata: dict[str, Any]
