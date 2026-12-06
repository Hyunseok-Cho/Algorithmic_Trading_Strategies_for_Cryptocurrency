"""Fixed entry-price barriers and a deliberately simplified OHLC liquidation model."""

from dataclasses import dataclass
from decimal import Decimal

from engine.portfolio import Portfolio
from guardrails.enums import MarketType, PositionSide
from guardrails.models import Candle


@dataclass(frozen=True, slots=True)
class RiskExit:
    price: Decimal
    reason: str
    liquidated: bool = False


def risk_exit(
    portfolio: Portfolio, candle: Candle, *, opening_only: bool = False
) -> RiskExit | None:
    position, config = portfolio.position, portfolio.request
    if position is None:
        return None
    long = position.side is PositionSide.LONG
    liquidation: Decimal | None = None
    if config.market_type is MarketType.PERPETUAL:
        reserve = config.maintenance_margin_rate + config.liquidation_fee_rate
        liquidation = (
            (position.quantity * position.entry_price - position.margin)
            / (position.quantity * (1 - reserve))
            if long
            else (position.quantity * position.entry_price + position.margin)
            / (position.quantity * (1 + reserve))
        )
    stop = (
        None
        if config.stop_loss_pct is None
        else position.entry_price * (1 + (-1 if long else 1) * config.stop_loss_pct / 100)
    )
    target = (
        None
        if config.take_profit_pct is None
        else position.entry_price * (1 + (1 if long else -1) * config.take_profit_pct / 100)
    )

    def adverse(price: Decimal, level: Decimal) -> bool:
        return price <= level if long else price >= level

    def favorable(price: Decimal, level: Decimal) -> bool:
        return price >= level if long else price <= level

    # Known opening gaps are resolved before queued signal orders.
    if liquidation is not None and adverse(candle.open, liquidation):
        return RiskExit(candle.open, "liquidation", True)
    if stop is not None and adverse(candle.open, stop):
        return RiskExit(candle.open, "stop_loss")
    if target is not None and favorable(candle.open, target):
        return RiskExit(candle.open, "take_profit")
    if opening_only:
        return None
    # OHLC cannot determine tick ordering: choose liquidation, then SL, then TP.
    worst, best = (candle.low, candle.high) if long else (candle.high, candle.low)
    if liquidation is not None and adverse(worst, liquidation):
        return RiskExit(max(liquidation, Decimal("0.000000000001")), "liquidation", True)
    if stop is not None and adverse(worst, stop):
        return RiskExit(stop, "stop_loss")
    if target is not None and favorable(best, target):
        return RiskExit(target, "take_profit")
    return None
