"""MACD state filters RSI entries; opposite RSI thresholds independently exit."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from guardrails.enums import DirectionMode, PositionSide, SignalAction, StrategyId
from guardrails.types import RiskPercent
from indicators.macd import MACD, MACDValue
from indicators.rsi import WilderRSI
from strategies.base import OrderIntent, StrategyContext
from strategies.common import StatefulStrategy, directional_intent
from strategies.macd.v1 import MACDParameters


class CombinedParameters(MACDParameters):
    rsi_period: Annotated[int, Field(strict=True, ge=2, le=10000)] = 14
    lower: RiskPercent = Decimal("38")
    upper: RiskPercent = Decimal("70")

    @model_validator(mode="after")
    def ordered_thresholds(self) -> Self:
        if self.lower >= self.upper:
            raise ValueError("RSI requires lower < upper")
        return self


class RSIMACDv1(StatefulStrategy):
    strategy_id = StrategyId.RSI_MACD
    strategy_version = "v1"
    parameters: CombinedParameters

    def __init__(self, parameters: CombinedParameters | None = None) -> None:
        super().__init__()
        self.parameters = parameters if parameters is not None else CombinedParameters()
        p = self.parameters
        self._rsi, self._macd = WilderRSI(p.rsi_period), MACD(p.fast, p.slow, p.signal)
        self.required_warmup_bars = max(p.rsi_period, self._macd.required_samples)

    def _entries(self, rsi: Decimal, macd: MACDValue) -> tuple[bool, bool]:
        return (
            macd.macd > macd.signal and rsi < self.parameters.lower,
            macd.macd < macd.signal and rsi > self.parameters.upper,
        )

    def _decide(
        self, rsi: Decimal, macd: MACDValue, context: StrategyContext
    ) -> OrderIntent | None:
        long_entry, short_entry = self._entries(rsi, macd)
        position = context.position
        if position is not None:
            exit_long = position.side is PositionSide.LONG and rsi > self.parameters.upper
            exit_short = position.side is PositionSide.SHORT and rsi < self.parameters.lower
            if not (exit_long or exit_short):
                return None
            if (exit_long and short_entry) or (exit_short and long_entry):
                return directional_intent(
                    bullish=long_entry, bearish=short_entry, mode=context.direction_mode
                )
            return OrderIntent(SignalAction.CLOSE)
        if long_entry and context.direction_mode is not DirectionMode.SHORT_ONLY:
            return OrderIntent(SignalAction.TARGET_LONG)
        if short_entry and context.direction_mode is not DirectionMode.LONG_ONLY:
            return OrderIntent(SignalAction.TARGET_SHORT)
        return None

    def on_bar(self, context: StrategyContext) -> OrderIntent | None:
        indices = self.new_indices(context)
        if not indices:
            return None
        for index in indices:
            close = context.history[index].close
            self._rsi.update(close)
            self._macd.update(close)
        if not context.trading_enabled or self._rsi.value is None or self._macd.value is None:
            return None
        return self._decide(self._rsi.value, self._macd.value, context)
