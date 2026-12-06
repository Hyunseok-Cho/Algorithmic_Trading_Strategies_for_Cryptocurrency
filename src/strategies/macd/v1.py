"""MACD histogram zero crossings, including equality on the previous bar."""

from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from guardrails.enums import StrategyId
from guardrails.models import Record
from indicators.macd import MACD
from strategies.base import OrderIntent, StrategyContext
from strategies.common import StatefulStrategy, directional_intent


class MACDParameters(Record):
    fast: Annotated[int, Field(strict=True, ge=1, le=10000)] = 12
    slow: Annotated[int, Field(strict=True, ge=1, le=10000)] = 26
    signal: Annotated[int, Field(strict=True, ge=1, le=10000)] = 9

    @model_validator(mode="after")
    def ordered_periods(self) -> Self:
        if self.fast >= self.slow:
            raise ValueError("MACD requires fast < slow")
        return self


class MACDv1(StatefulStrategy):
    strategy_id = StrategyId.MACD
    strategy_version = "v1"
    parameters: MACDParameters

    def __init__(self, parameters: MACDParameters | None = None) -> None:
        super().__init__()
        self.parameters = parameters if parameters is not None else MACDParameters()
        p = self.parameters
        self._macd = MACD(p.fast, p.slow, p.signal)
        self.required_warmup_bars = self._macd.required_samples
        self._previous_histogram: Decimal | None = None

    def on_bar(self, context: StrategyContext) -> OrderIntent | None:
        intent = None
        for index in self.new_indices(context):
            value = self._macd.update(context.history[index].close)
            previous = self._previous_histogram
            if value is not None:
                self._previous_histogram = value.histogram
                if (
                    index == len(context.history) - 1
                    and context.trading_enabled
                    and previous is not None
                ):
                    intent = directional_intent(
                        bullish=previous <= 0 and value.histogram > 0,
                        bearish=previous >= 0 and value.histogram < 0,
                        mode=context.direction_mode,
                    )
        return intent
