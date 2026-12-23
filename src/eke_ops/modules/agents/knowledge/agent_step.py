from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentStep:
    """One planner decision and, for tools, the evidence labels it produced."""

    action: str
    query: str | None = None
    document_id: str | None = None
    refs: tuple[str, ...] = ()
    error: str | None = None
    detail: dict = field(default_factory=dict)
