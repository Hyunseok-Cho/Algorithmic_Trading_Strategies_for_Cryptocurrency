"""Adverse slippage for modeled market fills."""

from decimal import Decimal


def execution_price(price: Decimal, *, buy: bool, slippage_bps: Decimal) -> Decimal:
    if (
        not price.is_finite()
        or price <= 0
        or not slippage_bps.is_finite()
        or not 0 <= slippage_bps < 10000
    ):
        raise ValueError("Invalid execution price or slippage")
    return price * (1 + (1 if buy else -1) * slippage_bps / Decimal(10000))
