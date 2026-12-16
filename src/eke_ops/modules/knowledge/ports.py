"""Read operations needed by the document use cases."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

from eke_ops.modules.knowledge.dto import DocumentAccess


class DocumentReader(Protocol):
    def list_for_organization(self, organization_id: str) -> list[DocumentAccess]: ...
    def get(self, document_id: str) -> DocumentAccess | None: ...
    def chunks(self, document_id: str) -> list[tuple[str, str]]: ...


OpenDocuments = Callable[[], AbstractContextManager[DocumentReader]]
