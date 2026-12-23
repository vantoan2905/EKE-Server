from datetime import date
from decimal import Decimal
from typing import ClassVar

from eke_ops.modules.erp.core import ErpValidationError, money, new_id, quantity
from eke_ops.modules.erp.core.numbers import ZERO
from eke_ops.modules.erp.masters.item import Item

from ..document_context import DocumentContext
from ..document_line import DocumentLine
from ..transaction_document import TransactionDocument
from .doctype import DocType
from .trade_side import TradeSide


class ItemDocType(DocType):
    """A document with item lines, priced and taxed, that may consume an earlier stage.

    `tracks` names the source-line quantity this doctype consumes, such as a sales
    order line's `fulfilled_qty` for a delivery note.
    """

    side: ClassVar[TradeSide]
    requires_warehouse: ClassVar[bool] = False
    tracks: ClassVar[str | None] = None

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        if "side" in cls.__dict__ and "party_type" not in cls.__dict__:
            cls.party_type = cls.side.party_type

    def validate_lines(self, document: TransactionDocument, context: DocumentContext) -> None:
        if not document.lines:
            raise ErpValidationError("add at least one item")
        for idx, line in enumerate(document.lines, start=1):
            line.idx = idx
            item = context.item(line.item_id)
            if line.qty <= 0:
                raise ErpValidationError(f"row {idx}: quantity must be positive")
            line.qty = quantity(line.qty)
            self.validate_warehouses(document, line, item, context)
            if line.rate is None:
                line.rate = self.default_rate(item, line, context)
            if line.rate < 0:
                raise ErpValidationError(f"row {idx}: rate cannot be negative")
            line.amount = money(line.qty * line.rate)
            if line.source_document_id or line.source_line_id:
                self.validate_source(document, line, context)

    def default_rate(self, item: Item, line: DocumentLine, context: DocumentContext) -> Decimal:
        return getattr(item, self.side.rate_field)

    def validate_warehouses(
        self,
        document: TransactionDocument,
        line: DocumentLine,
        item: Item,
        context: DocumentContext,
    ) -> None:
        line.target_warehouse_id = None
        if line.warehouse_id:
            context.warehouse(line.warehouse_id)
        elif self.requires_warehouse and item.is_stock_item:
            if not context.company.default_warehouse_id:
                raise ErpValidationError(f"row {line.idx}: a warehouse is required")
            line.warehouse_id = context.company.default_warehouse_id

    def validate_source(
        self, document: TransactionDocument, line: DocumentLine, context: DocumentContext
    ) -> None:
        if not self.tracks:
            raise ErpValidationError(f"{self.title} lines cannot reference other documents")
        source = context.linked(line.source_document_id, self.sources)
        if source.party_id != document.party_id:
            raise ErpValidationError(f"row {line.idx}: {source.name} has another party")
        source_line = source.line(line.source_line_id)
        if source_line is None or source_line.item_id != line.item_id:
            raise ErpValidationError(f"row {line.idx}: the line does not match {source.name}")
        remaining = source_line.remaining(self.tracks)
        if line.qty > remaining:
            raise ErpValidationError(f"row {line.idx}: only {remaining} left on {source.name}")

    def compute_totals(self, document: TransactionDocument) -> None:
        if document.tax_rate < 0:
            raise ErpValidationError("tax rate cannot be negative")
        document.net_total = money(sum((line.amount for line in document.lines), ZERO))
        document.tax_total = money(document.net_total * document.tax_rate / 100)
        document.grand_total = document.net_total + document.tax_total

    def on_submit(self, document: TransactionDocument, context: DocumentContext) -> None:
        self.consume(document, context, 1)

    def on_cancel(self, document: TransactionDocument, context: DocumentContext) -> None:
        self.consume(document, context, -1)

    def consume(self, document: TransactionDocument, context: DocumentContext, sign: int) -> None:
        """Add (submit) or return (cancel) this document's quantities on its sources."""
        if not self.tracks:
            return
        for line in document.lines:
            if not line.source_line_id:
                continue
            source = context.linked(line.source_document_id, self.sources)
            source_line = source.line(line.source_line_id)
            if sign > 0 and line.qty > source_line.remaining(self.tracks):
                remaining = source_line.remaining(self.tracks)
                raise ErpValidationError(f"row {line.idx}: only {remaining} left on {source.name}")
            setattr(source_line, self.tracks, getattr(source_line, self.tracks) + sign * line.qty)
            context.touch(source)

    def map_from(
        self, source: TransactionDocument, document_id: str, today: date
    ) -> TransactionDocument:
        if source.doctype not in self.sources or not self.tracks:
            return super().map_from(source, document_id, today)
        lines = [
            DocumentLine(
                id=new_id("line"),
                idx=0,
                item_id=line.item_id,
                qty=line.remaining(self.tracks),
                rate=line.rate,
                warehouse_id=line.warehouse_id,
                source_document_id=source.id,
                source_line_id=line.id,
            )
            for line in source.lines
            if line.remaining(self.tracks) > 0
        ]
        if not lines:
            raise ErpValidationError(f"nothing left on {source.name} for a {self.title}")
        return TransactionDocument(
            id=document_id,
            organization_id=source.organization_id,
            company_id=source.company_id,
            doctype=self.slug,
            posting_date=today,
            party_id=source.party_id,
            tax_rate=source.tax_rate,
            lines=lines,
        )
