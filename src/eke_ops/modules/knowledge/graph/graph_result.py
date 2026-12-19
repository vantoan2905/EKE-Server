from pydantic import BaseModel

from .graph_edge import GraphEdge
from .graph_node import GraphNode


class GraphResult(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
