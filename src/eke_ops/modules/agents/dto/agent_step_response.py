from pydantic import BaseModel


class AgentStepResponse(BaseModel):
    action: str
    query: str | None = None
    document_id: str | None = None
    refs: list[str] = []
    error: str | None = None
