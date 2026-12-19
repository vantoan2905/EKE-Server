from typing import Protocol

from .graph_result import GraphResult


class GraphProjection(Protocol):
    def explore(self, organization_id: str, evidence: GraphResult) -> GraphResult:
        """Refresh a graph projection and return only the supplied authorized facts."""
        ...
