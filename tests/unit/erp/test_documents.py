from decimal import Decimal

import pytest

from eke_ops.modules.erp.core import DocStatus, ErpStateError, ErpValidationError
from eke_ops.modules.erp.transactions.dto import ErpDocumentInput
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal

ADMIN = Principal("admin", "org", "Organization Admin", frozenset(), frozenset())
SALES = Principal("sales", "org", "Sales Manager", frozenset(), frozenset())

D = Decimal


def receive_stock(erp, qty="10", rate="30"):
    entry = erp.create(
        "stock-entry",
        stock_entry_type="Material Receipt",
        lines=[{"item_id": "widget", "qty": qty, "rate": rate}],
    )
    return erp.submit("stock-entry", entry)


def test_drafts_get_names_totals_and_default_rates(erp):
    order = erp.create(
        "sales-order",
        party_id="cust",
        tax_rate="10",
        lines=[{"item_id": "widget", "qty": "2"}, {"item_id": "service", "qty": "1", "rate": "90"}],
    )
    assert order.name == "SO-2026-00001" and order.status == "Draft"
    assert [line.amount for line in order.lines] == [D("100.00"), D("90.00")]
    assert (order.net_total, order.tax_total, order.grand_total) == (
        D("190.00"),
        D("19.00"),
        D("209.00"),
    )


def test_validation_rejects_bad_drafts(erp):
    with pytest.raises(ErpValidationError, match="customer is required"):
        erp.create("sales-order", lines=[{"item_id": "widget", "qty": "1"}])
    with pytest.raises(ErpValidationError, match="customer is required"):
        erp.create("sales-order", party_id="supp", lines=[{"item_id": "widget", "qty": "1"}])
    with pytest.raises(ErpValidationError, match="at least one item"):
        erp.create("quotation", party_id="cust")
    with pytest.raises(ErpValidationError, match="quantity must be positive"):
        erp.create("quotation", party_id="cust", lines=[{"item_id": "widget", "qty": "0"}])
    with pytest.raises(ErpValidationError, match="unknown warehouse"):
        erp.create(
            "delivery-note",
            party_id="cust",
            lines=[{"item_id": "widget", "qty": "1", "warehouse_id": "elsewhere"}],
        )


def test_the_selling_cycle_posts_stock_ledger_and_payments(erp):
    receive_stock(erp)  # 10 widgets at 30
    assert erp.ledger.balance("stock") == D("300.00")
    quotation = erp.submit(
        "quotation",
        erp.create("quotation", party_id="cust", lines=[{"item_id": "widget", "qty": "4"}]),
    )
    order = erp.service.make(ADMIN, "quotation", quotation.id, "sales-order")
    assert order.lines[0].source_line_id == quotation.lines[0].id
    order = erp.submit("sales-order", order)
    assert erp.stored(quotation).status == "Ordered"
    assert order.status == "To Deliver and Bill"

    delivery = erp.submit(
        "delivery-note", erp.service.make(ADMIN, "sales-order", order.id, "delivery-note")
    )
    assert erp.ledger.voucher(delivery.id) == {"cogs": D("120.00"), "stock": D("-120.00")}
    assert erp.stock.balance("widget", "stores").actual_qty == D(6)
    assert erp.stored(order).status == "To Bill"

    invoice = erp.submit(
        "sales-invoice", erp.service.make(ADMIN, "sales-order", order.id, "sales-invoice")
    )
    assert erp.ledger.voucher(invoice.id) == {"receivable": D("200.00"), "income": D("-200.00")}
    assert (invoice.status, invoice.outstanding_amount) == ("Unpaid", D("200.00"))
    assert erp.stored(order).status == "Completed"

    payment = erp.service.make(ADMIN, "sales-invoice", invoice.id, "payment-entry")
    assert (payment.payment_type, payment.paid_amount) == ("Receive", D("200.00"))
    payment = erp.service.update(
        ADMIN,
        "payment-entry",
        payment.id,
        payment_body(payment, paid="150", allocated="150"),
    )
    erp.submit("payment-entry", payment)
    assert erp.stored(invoice).outstanding_amount == D("50.00")
    assert erp.stored(invoice).status == "Partly Paid"
    assert erp.ledger.balance("receivable") == D("50.00")
    assert erp.ledger.balance("bank") == D("150.00")


def payment_body(payment, paid, allocated):
    return ErpDocumentInput(
        company_id="co",
        party_id=payment.party_id,
        payment_type=payment.payment_type,
        paid_amount=paid,
        lines=[{"source_document_id": payment.lines[0].source_document_id, "amount": allocated}],
    )


def test_quantities_cannot_exceed_what_is_open(erp):
    receive_stock(erp)
    order = erp.submit(
        "sales-order",
        erp.create("sales-order", party_id="cust", lines=[{"item_id": "widget", "qty": "2"}]),
    )
    with pytest.raises(ErpValidationError, match="only 2.000000 left"):
        erp.create(
            "delivery-note",
            party_id="cust",
            lines=[
                {
                    "item_id": "widget",
                    "qty": "3",
                    "source_document_id": order.id,
                    "source_line_id": order.lines[0].id,
                }
            ],
        )
    erp.submit("delivery-note", erp.service.make(ADMIN, "sales-order", order.id, "delivery-note"))
    with pytest.raises(ErpValidationError, match="nothing left"):
        erp.service.make(ADMIN, "sales-order", order.id, "delivery-note")


def test_negative_stock_is_refused_and_nothing_is_saved(erp):
    note = erp.create("delivery-note", party_id="cust", lines=[{"item_id": "widget", "qty": "1"}])
    with pytest.raises(ErpValidationError, match="insufficient stock"):
        erp.submit("delivery-note", note)
    assert erp.stored(note).docstatus == DocStatus.DRAFT


def test_cancel_reverses_postings_and_requires_linked_documents_cancelled_first(erp):
    receive_stock(erp)
    order = erp.submit(
        "sales-order",
        erp.create("sales-order", party_id="cust", lines=[{"item_id": "widget", "qty": "5"}]),
    )
    delivery = erp.submit(
        "delivery-note", erp.service.make(ADMIN, "sales-order", order.id, "delivery-note")
    )
    with pytest.raises(ErpStateError, match="DN-2026-00001"):
        erp.service.cancel(ADMIN, "sales-order", order.id)
    cancelled = erp.service.cancel(ADMIN, "delivery-note", delivery.id)
    assert cancelled.status == "Cancelled"
    assert erp.ledger.voucher(delivery.id) == {}
    assert erp.ledger.balance("stock") == D("300.00") and erp.ledger.balance("cogs") == 0
    assert erp.stock.balance("widget", "stores").actual_qty == D(10)
    assert erp.stored(order).lines[0].fulfilled_qty == 0
    assert erp.stored(order).status == "To Deliver and Bill"

    amended = erp.service.amend(ADMIN, "delivery-note", delivery.id)
    assert (amended.name, amended.amended_from, amended.docstatus) == (
        "DN-2026-00001-1",
        delivery.id,
        DocStatus.DRAFT,
    )
    with pytest.raises(ErpStateError, match="only drafts"):
        erp.service.update(
            ADMIN, "delivery-note", delivery.id, ErpDocumentInput(company_id="co", party_id="cust")
        )


def test_the_buying_cycle_clears_stock_received_but_not_billed(erp):
    order = erp.submit(
        "purchase-order",
        erp.create(
            "purchase-order",
            party_id="supp",
            tax_rate="10",
            lines=[{"item_id": "widget", "qty": "10"}, {"item_id": "service", "qty": "1"}],
        ),
    )
    receipt = erp.submit(
        "purchase-receipt", erp.service.make(ADMIN, "purchase-order", order.id, "purchase-receipt")
    )
    # Only the stock item is received into stock, at the order rate.
    assert erp.ledger.voucher(receipt.id) == {"stock": D("300.00"), "srbnb": D("-300.00")}
    invoice = erp.submit(
        "purchase-invoice", erp.service.make(ADMIN, "purchase-order", order.id, "purchase-invoice")
    )
    assert erp.ledger.voucher(invoice.id) == {
        "payable": D("-418.00"),
        "srbnb": D("300.00"),
        "expense": D("80.00"),
        "input_tax": D("38.00"),
    }
    assert erp.ledger.balance("srbnb") == 0
    assert erp.stored(order).status == "Completed"
    payment = erp.submit(
        "payment-entry", erp.service.make(ADMIN, "purchase-invoice", invoice.id, "payment-entry")
    )
    assert payment.payment_type == "Pay" and erp.stored(invoice).status == "Paid"
    assert erp.ledger.balance("payable") == 0 and erp.ledger.balance("bank") == D("-418.00")


def test_stock_transfers_keep_value_and_post_nothing(erp):
    receive_stock(erp, qty="3", rate="10.01")
    transfer = erp.submit(
        "stock-entry",
        erp.create(
            "stock-entry",
            stock_entry_type="Material Transfer",
            lines=[{"item_id": "widget", "qty": "2", "target_warehouse_id": "shop"}],
        ),
    )
    assert erp.ledger.voucher(transfer.id) == {}
    moved = erp.stock.balance("widget", "shop")
    left = erp.stock.balance("widget", "stores")
    assert moved.stock_value + left.stock_value == D("30.03")
    assert moved.actual_qty == D(2)


def test_stock_entries_only_take_stock_items(erp):
    with pytest.raises(ErpValidationError, match="not a stock item"):
        erp.create(
            "stock-entry",
            stock_entry_type="Material Issue",
            lines=[{"item_id": "service", "qty": "1"}],
        )


def test_payments_cannot_allocate_more_than_is_outstanding(erp):
    invoice = erp.submit(
        "sales-invoice",
        erp.create("sales-invoice", party_id="cust", lines=[{"item_id": "service", "qty": "1"}]),
    )
    with pytest.raises(ErpValidationError, match="outstanding"):
        erp.create(
            "payment-entry",
            payment_type="Receive",
            party_id="cust",
            paid_amount="500",
            lines=[{"source_document_id": invoice.id, "amount": "101"}],
        )
    advance = erp.submit(
        "payment-entry",
        erp.create(
            "payment-entry",
            payment_type="Receive",
            party_id="cust",
            paid_amount="150",
            lines=[{"source_document_id": invoice.id, "amount": "100"}],
        ),
    )
    assert advance.outstanding_amount == D("50.00")  # Unallocated advance.
    assert erp.ledger.balance("receivable") == D("-50.00")
    with pytest.raises(ErpStateError, match="PAY-2026-00001"):
        erp.service.cancel(ADMIN, "sales-invoice", invoice.id)
    erp.service.cancel(ADMIN, "payment-entry", advance.id)
    assert erp.stored(invoice).status == "Unpaid"


def test_permissions_follow_the_doctype_area_and_are_audited(erp):
    order = erp.create(
        "sales-order", SALES, party_id="cust", lines=[{"item_id": "widget", "qty": "1"}]
    )
    erp.submit("sales-order", order, SALES)
    with pytest.raises(AuthorizationDenied):
        erp.create(
            "sales-invoice", SALES, party_id="cust", lines=[{"item_id": "widget", "qty": "1"}]
        )
    denied = erp.audit[-1]
    assert denied[1:] == ("accounts:write", "erp_document", None, False, "role_denied")
    assert ("selling:submit", "erp_document", order.id, True, "submitted") in [
        event[1:] for event in erp.audit
    ]


def test_invoice_status_turns_overdue_with_the_date(erp):
    invoice = erp.submit(
        "sales-invoice",
        erp.create(
            "sales-invoice",
            party_id="cust",
            posting_date="2026-01-01",
            due_date="2026-01-31",
            lines=[{"item_id": "service", "qty": "1"}],
        ),
    )
    assert invoice.status == "Overdue"
    erp.stored(invoice).status = "Unpaid"
    assert erp.service.get(ADMIN, "sales-invoice", invoice.id).status == "Overdue"
    assert [d.status for d in erp.service.list(ADMIN, "sales-invoice")] == ["Overdue"]
