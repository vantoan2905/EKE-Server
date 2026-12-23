from collections.abc import Sequence
from typing import Protocol

from eke_ops.modules.erp.core.voucher import Voucher

from .gl_entry import GlEntry


class Ledger(Protocol):
    def post(self, voucher: Voucher, entries: Sequence[GlEntry]) -> None: ...

    def reverse(self, voucher: Voucher) -> None:
        """Cancel a voucher's entries by posting their mirror image."""
        ...
