"""Request and response contracts for the RAG endpoint."""
from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    version: int
    score: float


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    answer_mode: str
