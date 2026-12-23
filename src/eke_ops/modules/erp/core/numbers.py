"""Decimal rounding used across ERP calculations; amounts never use floats."""

from decimal import ROUND_HALF_UP, Decimal

MONEY = Decimal("0.01")
QUANTITY = Decimal("0.000001")
ZERO = Decimal("0")


def to_decimal(value: object) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def money(value: object) -> Decimal:
    return to_decimal(value).quantize(MONEY, ROUND_HALF_UP)


def quantity(value: object) -> Decimal:
    return to_decimal(value).quantize(QUANTITY, ROUND_HALF_UP)
