from pydantic import BaseModel

from .ocr_extracted_field import OCRExtractedField


class OCRExtractionResponse(BaseModel):
    model: str
    fields: list[OCRExtractedField]
    discarded: int
