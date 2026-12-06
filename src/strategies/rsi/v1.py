"""Original RSI v1 threshold signals; no protective SL/TP and no crossing requirement."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from guardrails.enums import DirectionMode, SignalAction, StrategyId
from guardrails.models import BacktestConfig, Record
from guardrails.types import RiskPercent
from indicators import WilderRSI
from strategies.base import OrderIntent, StrategyContext
from strategies.common import RiskRule, validate_protection


class RSIParameters(Record):
    period: Annotated[int, Field(strict=True, ge=2, le=10000)] = 14
    lower: RiskPercent = Decimal("38")
    upper: RiskPercent = Decimal("70")

    @model_validator(mode="after")
    def ordered_thresholds(self) -> Self:
        if self.lower >= self.upper:
            raise ValueError("RSI requires 0 < lower < upper < 100")
        return self


class RSIv1:
    strategy_version = "v1"
    risk_rule: RiskRule = "none"

    def __init__(self, parameters: RSIParameters | None = None) -> None:
        self.parameters = parameters if parameters is not None else RSIParameters()
        self.required_warmup_bars = self.parameters.period
        self._rsi = WilderRSI(self.parameters.period)
        self._processed = 0

    def validate_config(self, config: BacktestConfig) -> None:
        if (
            config.strategy_id is not StrategyId.RSI
            or config.strategy_version != self.strategy_version
        ):
            raise ValueError(f"RSI requires rsi/{self.strategy_version} configuration")
        validate_protection(config, self.risk_rule)
        if RSIParameters.model_validate(config.strategy_parameters) != self.parameters:
            raise ValueError("Strategy parameters do not match configuration")
        if self._processed:
            raise ValueError("Use a fresh strategy instance for each backtest")

    def on_bar(self, context: StrategyContext) -> OrderIntent | None:
        size = len(context.history)
        if size < self._processed:
            raise ValueError("Cannot process earlier history with the same RSI instance")
        if size == self._processed:
            return None
        for index in range(self._processed, size):
            self._rsi.update(context.history[index].close)
        self._processed = size
        value = self._rsi.value
        if value is None or not context.trading_enabled:
            return None
        if value < self.parameters.lower:
            return OrderIntent(
                SignalAction.CLOSE
                if context.direction_mode is DirectionMode.SHORT_ONLY
                else SignalAction.TARGET_LONG
            )
        if value > self.parameters.upper:
            return OrderIntent(
                SignalAction.CLOSE
                if context.direction_mode is DirectionMode.LONG_ONLY
                else SignalAction.TARGET_SHORT
            )
        return None
