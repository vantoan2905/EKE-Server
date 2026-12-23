from typing import Protocol

from .transaction_document import TransactionDocument


class DocumentStore(Protocol):
    def get(
        self, organization_id: str, document_id: str, for_update: bool = False
    ) -> TransactionDocument | None: ...

    def add(self, document: TransactionDocument) -> None: ...

    def save(self, document: TransactionDocument) -> None: ...

    def linked_submitted(self, document_id: str) -> list[str]:
        """Names of submitted documents with lines that reference this document."""
        ...
