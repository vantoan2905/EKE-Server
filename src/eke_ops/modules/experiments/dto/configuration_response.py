from pydantic import BaseModel

from ..configuration_record import ConfigurationRecord


class ConfigurationResponse(BaseModel):
    id: str
    retriever: str
    top_k: int
    answer_mode: str
    options: dict

    @classmethod
    def of(cls, record: ConfigurationRecord) -> "ConfigurationResponse":
        return cls(
            id=record.id,
            retriever=record.retriever,
            top_k=record.top_k,
            answer_mode=record.answer_mode,
            options=record.options,
        )
