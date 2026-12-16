"""The mode catalog shown in the OCR workspace."""

from eke_sdk import OCRMode
from pydantic import BaseModel


class OCRModesResponse(BaseModel):
    count: int
    modes: tuple[OCRMode, ...]
