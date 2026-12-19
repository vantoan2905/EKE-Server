from dataclasses import dataclass

from eke_ops.modules.identity.policy import Principal


@dataclass(frozen=True)
class SearchRequest:
    principal: Principal
    query: str
    top_k: int = 5
    document_id: str | None = None
    version_id: str | None = None
