from pydantic import BaseModel


class DocumentSummary(BaseModel):
    id: str
    title: str
    version: int
    classification: str
