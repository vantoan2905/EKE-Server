from dataclasses import dataclass, field


@dataclass(frozen=True)
class ConfigurationRecord:
    id: str
    retriever: str
    top_k: int
    options: dict = field(default_factory=dict)

    @property
    def answer_mode(self) -> str:
        return self.options.get("answer_mode", "extractive")

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "retriever": self.retriever,
            "top_k": self.top_k,
            "options": dict(self.options),
        }
