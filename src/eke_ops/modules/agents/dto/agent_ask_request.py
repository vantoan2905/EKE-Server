from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentAskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10, description="Hits per search")
    planner: Literal["heuristic", "slm", "openai"] = "heuristic"
    retriever: Literal["keyword", "dense", "hybrid"] | None = None
    max_tool_calls: int = Field(default=4, ge=1, le=8)
