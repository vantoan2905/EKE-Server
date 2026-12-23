from pydantic import BaseModel

from eke_ops.modules.chatbot.dto import Citation


class AgentStepResponse(BaseModel):
    action: str
    query: str | None = None
    document_id: str | None = None
    refs: list[str] = []
    error: str | None = None


class AgentAskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    answer_mode: str
    terminated: str
    steps: list[AgentStepResponse]
