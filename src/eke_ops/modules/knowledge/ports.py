"""Read operations needed by the document use cases."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.dto import DocumentAccess
from eke_ops.modules.knowledge.dto.document_access_settings import DocumentAccessSettings


class DocumentReader(Protocol):
    def list_for_organization(self, organization_id: str) -> list[DocumentAccess]: ...
    def get(self, document_id: str, *, for_update: bool = False) -> DocumentAccess | None: ...
    def chunks(self, document_id: str) -> list[tuple[str, str]]: ...
    def principal(self, user_id: str) -> Principal | None: ...
    def users_in_organization(self, organization_id: str, user_ids: set[str]) -> bool: ...
    def replace_access(self, document_id: str, settings: DocumentAccessSettings) -> None: ...


OpenDocuments = Callable[[], AbstractContextManager[DocumentReader]]
