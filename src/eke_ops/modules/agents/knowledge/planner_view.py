from dataclasses import dataclass

from .agent_step import AgentStep
from .evidence import EvidenceLedger


@dataclass(frozen=True)
class PlannerView:
    """What a planner may see: the question, its own steps and the evidence so far."""

    question: str
    steps: tuple[AgentStep, ...]
    evidence: EvidenceLedger
    tools_left: int
