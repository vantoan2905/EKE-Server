from pydantic import BaseModel


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    version: int
    score: float
