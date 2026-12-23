from dataclasses import dataclass


@dataclass(frozen=True)
class TradeSide:
    """What differs between selling and buying; the document logic is otherwise shared."""

    party_type: str
    party_account: str
    tax_account: str
    rate_field: str
    stock_direction: int
    invoice_doctype: str
    payment_type: str

    @property
    def party_sign(self) -> int:
        """+1 when the party owes us (debit), -1 when we owe the party (credit)."""
        return -self.stock_direction


SELLING = TradeSide(
    party_type="Customer",
    party_account="receivable",
    tax_account="output_tax",
    rate_field="selling_rate",
    stock_direction=-1,
    invoice_doctype="sales-invoice",
    payment_type="Receive",
)
BUYING = TradeSide(
    party_type="Supplier",
    party_account="payable",
    tax_account="input_tax",
    rate_field="buying_rate",
    stock_direction=1,
    invoice_doctype="purchase-invoice",
    payment_type="Pay",
)
