"""Shared direction policy, incremental history checks, and version validation."""

from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Literal

from guardrails.enums import DirectionMode, SignalAction, StrategyId
from guardrails.models import BacktestConfig, Record
from strategies.base import OrderIntent, StrategyContext

RiskRule = Literal["none", "sl", "sl_tp", "sl_optional_tp"]


def directional_intent(*, bullish: bool, bearish: bool, mode: DirectionMode) -> OrderIntent | None:
    if bullish:
        return OrderIntent(
            SignalAction.CLOSE if mode is DirectionMode.SHORT_ONLY else SignalAction.TARGET_LONG
        )
    if bearish:
        return OrderIntent(
            SignalAction.CLOSE if mode is DirectionMode.LONG_ONLY else SignalAction.TARGET_SHORT
        )
    return None


def validate_protection(config: BacktestConfig, rule: RiskRule) -> None:
    stop, target = config.stop_loss_pct, config.take_profit_pct
    if rule == "none" and (stop is not None or target is not None):
        raise ValueError("This version does not enable SL/TP")
    if rule == "sl" and (stop is None or target is not None):
        raise ValueError("This version requires SL and forbids TP")
    if rule == "sl_tp" and (stop is None or target is None):
        raise ValueError("This version requires SL and TP")
    if rule == "sl_optional_tp" and stop is None:
        raise ValueError("This version requires SL")


def matched_allocation_pct(config: BacktestConfig) -> Decimal:
    """Match 100%-allocated 1x entry notional, including the opening fee."""
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        return (
            Decimal(100)
            * (Decimal(1) / config.leverage + config.fee_rate_open)
            / (1 + config.fee_rate_open)
        )


def matched_config(config: BacktestConfig) -> BacktestConfig:
    return BacktestConfig.model_validate(
        config.model_dump() | {"allocation_pct": matched_allocation_pct(config)}
    )


class StatefulStrategy:
    strategy_id: StrategyId
    strategy_version: str
    risk_rule: RiskRule = "none"
    parameters: Record

    def __init__(self) -> None:
        self._processed = 0
        self._last_time: datetime | None = None

    def validate_config(self, config: BacktestConfig) -> None:
        if (
            config.strategy_id is not self.strategy_id
            or config.strategy_version != self.strategy_version
        ):
            raise ValueError(f"Strategy requires {self.strategy_id}/{self.strategy_version}")
        if type(self.parameters).model_validate(config.strategy_parameters) != self.parameters:
            raise ValueError("Strategy parameters do not match configuration")
        if self._processed:
            raise ValueError("Use a fresh strategy instance for each backtest")
        validate_protection(config, self.risk_rule)

    def new_indices(self, context: StrategyContext) -> range:
        size = len(context.history)
        if size < self._processed:
            raise ValueError("Cannot process earlier history with the same strategy instance")
        if self._processed and context.history[self._processed - 1].time != self._last_time:
            raise ValueError("History changed; use a fresh strategy instance")
        indices = range(self._processed, size)
        self._processed = size
        if size:
            self._last_time = context.history[-1].time
        return indices
