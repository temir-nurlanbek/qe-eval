"""Exact money handling (Decimal, 2 dp) and display formatting."""
from decimal import Decimal

CENT = Decimal("0.01")


def D(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT)


def money(x) -> str:
    return f"${D(x):,.2f}"
