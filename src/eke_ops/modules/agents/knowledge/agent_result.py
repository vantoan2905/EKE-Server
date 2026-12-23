from dataclasses import dataclass

from eke_ops.modules.retrieval.ports import SearchHit

from .agent_step import AgentStep


@dataclass(frozen=True)
class AgentResult:
    answer: str
    cited: tuple[tuple[str, SearchHit], ...]
    steps: tuple[AgentStep, ...]
    terminated: str
    planner: str
    evidence_chunk_ids: tuple[str, ...]
