from pydantic import BaseModel


class OCRRegion(BaseModel):
    text: str
    confidence: float | None
    polygon: list[tuple[float, float]]
