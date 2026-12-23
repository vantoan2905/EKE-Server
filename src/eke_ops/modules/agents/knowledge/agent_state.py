from typing import TypedDict

from eke_ops.modules.identity.policy import Principal

from .actions import Action
from .agent_result import AgentResult
from .agent_step import AgentStep
from .evidence import EvidenceLedger


class AgentState(TypedDict):
    principal: Principal
    question: str
    top_k: int
    ledger: EvidenceLedger
    steps: list[AgentStep]
    tool_calls: int
    action: Action | None
    result: AgentResult | None
