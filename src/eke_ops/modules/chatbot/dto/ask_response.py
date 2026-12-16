from pydantic import BaseModel

from .citation import Citation


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    answer_mode: str
