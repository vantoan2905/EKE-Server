from dataclasses import fields

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpDocument, ErpDocumentLine
from eke_ops.modules.erp.core import DocStatus
from eke_ops.modules.erp.core.numbers import ZERO

from .document_line import DocumentLine
from .transaction_document import TransactionDocument

HEADER = tuple(
    f.name
    for f in fields(TransactionDocument)
    if f.name not in {"lines", "created_at", "modified_at"}
)
LINE = tuple(f.name for f in fields(DocumentLine))


def to_line(row: ErpDocumentLine) -> DocumentLine:
    return DocumentLine(**{name: getattr(row, name) for name in LINE})


def to_document(row: ErpDocument, lines: list[DocumentLine]) -> TransactionDocument:
    values = {name: getattr(row, name) for name in HEADER}
    values["docstatus"] = DocStatus(row.docstatus)
    return TransactionDocument(
        **values, created_at=row.created_at, modified_at=row.modified_at, lines=lines
    )


def line_row(document_id: str, line: DocumentLine) -> ErpDocumentLine:
    values = {name: getattr(line, name) for name in LINE}
    values["rate"] = line.rate if line.rate is not None else ZERO
    return ErpDocumentLine(document_id=document_id, **values)


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self, organization_id: str, document_id: str, for_update: bool = False
    ) -> TransactionDocument | None:
        statement = select(ErpDocument).where(
            ErpDocument.id == document_id, ErpDocument.organization_id == organization_id
        )
        if for_update:
            statement = statement.with_for_update()
        row = self.session.scalars(statement).first()
        if row is None:
            return None
        lines = self.session.scalars(
            select(ErpDocumentLine)
            .where(ErpDocumentLine.document_id == document_id)
            .order_by(ErpDocumentLine.idx)
        )
        return to_document(row, [to_line(line) for line in lines])

    def add(self, document: TransactionDocument) -> None:
        values = {name: getattr(document, name) for name in HEADER}
        values["docstatus"] = int(document.docstatus)
        self.session.add(ErpDocument(**values))
        self.session.flush()
        self.session.add_all(line_row(document.id, line) for line in document.lines)
        self.session.flush()

    def save(self, document: TransactionDocument) -> None:
        row = self.session.get_one(ErpDocument, document.id)
        for name in HEADER:
            setattr(row, name, getattr(document, name))
        row.docstatus = int(document.docstatus)
        kept = [line.id for line in document.lines]
        self.session.execute(
            delete(ErpDocumentLine).where(
                ErpDocumentLine.document_id == document.id, ErpDocumentLine.id.not_in(kept)
            )
        )
        self.session.flush()
        for line in document.lines:
            self.session.merge(line_row(document.id, line))
        self.session.flush()

    def delete(self, document_id: str) -> None:
        self.session.execute(delete(ErpDocument).where(ErpDocument.id == document_id))
        self.session.flush()

    def linked_submitted(self, document_id: str) -> list[str]:
        statement = (
            select(ErpDocument.name)
            .join(ErpDocumentLine, ErpDocumentLine.document_id == ErpDocument.id)
            .where(
                ErpDocumentLine.source_document_id == document_id,
                ErpDocument.docstatus == int(DocStatus.SUBMITTED),
            )
            .distinct()
            .order_by(ErpDocument.name)
        )
        return list(self.session.scalars(statement))

    def list(
        self,
        organization_id: str,
        doctype: str,
        company_id: str | None = None,
        status: str | None = None,
        party_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[TransactionDocument]:
        """Document headers, newest first; lines are not loaded."""
        statement = select(ErpDocument).where(
            ErpDocument.organization_id == organization_id, ErpDocument.doctype == doctype
        )
        for column, value in (
            (ErpDocument.company_id, company_id),
            (ErpDocument.status, status),
            (ErpDocument.party_id, party_id),
        ):
            if value:
                statement = statement.where(column == value)
        rows = self.session.scalars(
            statement.order_by(ErpDocument.posting_date.desc(), ErpDocument.name.desc())
            .limit(limit)
            .offset(offset)
        )
        return [to_document(row, []) for row in rows]
