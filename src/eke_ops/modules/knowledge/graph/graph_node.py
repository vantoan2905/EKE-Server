from pydantic import BaseModel


class GraphNode(BaseModel):
    id: str
    label: str
    kind: str
