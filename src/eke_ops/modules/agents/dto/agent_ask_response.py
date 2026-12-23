from pydantic import BaseModel

from eke_ops.modules.chatbot.dto import Citation

from .agent_step_response import AgentStepResponse


class AgentAskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    answer_mode: str
    terminated: str
    steps: list[AgentStepResponse]
