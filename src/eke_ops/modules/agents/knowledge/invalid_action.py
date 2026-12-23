from dataclasses import dataclass


@dataclass(frozen=True)
class Invalid:
    """The planner produced output that is not a valid action."""

    reason: str
