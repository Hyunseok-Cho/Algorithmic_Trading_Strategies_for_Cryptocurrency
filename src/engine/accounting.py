"""Fixed-precision cash settlement; prices and quantities keep 50-digit working precision."""

from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from guardrails.enums import PositionSide

MONEY_QUANTUM = Decimal("0.000000000001")


def money(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("Settlement amount must be finite")
    with localcontext() as context:
        context.prec = 50
        return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_EVEN)


def price_pnl(
    side: PositionSide, quantity: Decimal, entry: Decimal, exit_price: Decimal
) -> Decimal:
    return money((1 if side is PositionSide.LONG else -1) * quantity * (exit_price - entry))
