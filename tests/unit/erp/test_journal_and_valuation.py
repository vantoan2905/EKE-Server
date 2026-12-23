from decimal import Decimal

import pytest

from eke_ops.modules.erp.accounting import Journal
from eke_ops.modules.erp.core import ErpValidationError
from eke_ops.modules.erp.stock import BinState, MovingAverage

D = Decimal


def test_journal_merges_nets_and_balances():
    journal = Journal().debit("cash", D("100")).credit("sales", D("80")).credit("tax", D("20"))
    journal.debit("sales", D("5")).credit("cash", D("5"))
    entries = {e.account_id: (e.debit, e.credit) for e in journal.entries()}
    assert entries == {"cash": (D("95.00"), 0), "sales": (0, D("75.00")), "tax": (0, D("20.00"))}


def test_journal_rejects_unbalanced_entries_and_drops_zero_lines():
    with pytest.raises(ErpValidationError, match="not equal"):
        Journal().debit("cash", D("10")).credit("sales", D("9.99")).entries()
    assert Journal().debit("stock", D(0)).credit("cogs", D(0)).entries() == []


def test_moving_average_values_receipts_and_issues():
    valuation = MovingAverage()
    first = valuation.apply(BinState(), D(10), D(30))
    second = valuation.apply(first.state, D(10), D(40))
    assert (second.state.actual_qty, second.state.valuation_rate) == (D(20), D(35))
    issued = valuation.apply(second.state, D(-4), D(0))
    assert issued.value_difference == D("-140.00")
    assert issued.state.stock_value == D("560.00")


def test_moving_average_forbids_negative_stock_and_clears_the_last_unit():
    valuation = MovingAverage()
    state = valuation.apply(BinState(), D(3), D("3.333333")).state
    with pytest.raises(ErpValidationError, match="insufficient stock"):
        valuation.apply(state, D(-4), D(0))
    empty = valuation.apply(state, D(-3), D(0))
    assert empty.state.stock_value == 0 and empty.value_difference == -state.stock_value


def test_exact_changes_undo_a_receipt_after_later_movements():
    valuation = MovingAverage()
    receipt = valuation.apply(BinState(), D(10), D(30))
    later = valuation.apply(receipt.state, D(10), D(50))
    undone = valuation.change(later.state, D(-10), -receipt.value_difference)
    assert (undone.state.actual_qty, undone.state.stock_value) == (D(10), D("500.00"))
