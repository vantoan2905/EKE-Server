from typing import Literal

from pydantic import BaseModel, Field

from ..configuration_record import ConfigurationRecord


class ConfigurationCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=60, pattern=r"^[A-Za-z0-9_-]+$")
    retriever: Literal["keyword", "dense", "hybrid"]
    top_k: int = Field(default=3, ge=1, le=20)
    answer_mode: Literal["extractive", "slm", "openai"] = "extractive"
    dense_min_score: float | None = Field(default=None, ge=-1, le=1)
    pipeline: Literal["rag", "agent"] = "rag"
    max_tool_calls: int = Field(default=4, ge=1, le=8)

    def record(self) -> ConfigurationRecord:
        options: dict = {"answer_mode": self.answer_mode}
        if self.pipeline == "agent":
            options |= {"pipeline": "agent", "max_tool_calls": self.max_tool_calls}
        if self.dense_min_score is not None:
            options["dense_min_score"] = self.dense_min_score
        return ConfigurationRecord(self.id or "", self.retriever, self.top_k, options)
