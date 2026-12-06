"""Outer-band crossing entries with a fixed or rolling middle-band exit."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from guardrails.enums import DirectionMode, PositionSide, SignalAction, StrategyId
from guardrails.models import BandSnapshot, Record, StrategyDiagnostics
from guardrails.types import PositiveAmount
from indicators.bollinger import Bands, bollinger_bands
from strategies.base import OrderIntent, StrategyContext
from strategies.common import StatefulStrategy, directional_intent


class BollingerParameters(Record):
    period: Annotated[int, Field(strict=True, ge=2, le=10000)] = 20
    deviations: PositiveAmount = Decimal("2")
    exit_middle: Literal["dynamic", "fixed"] = "dynamic"


class BollingerV1(StatefulStrategy):
    strategy_id = StrategyId.BOLLINGER_MR
    strategy_version = "v1"
    parameters: BollingerParameters

    def __init__(self, parameters: BollingerParameters | None = None) -> None:
        super().__init__()
        self.parameters = parameters if parameters is not None else BollingerParameters()
        self.required_warmup_bars = self.parameters.period
        self.signal_bands: dict[datetime, Bands] = {}
        self._entry_middle: Decimal | None = None

    def on_bar(self, context: StrategyContext) -> OrderIntent | None:
        if (
            not self.new_indices(context)
            or not context.trading_enabled
            or len(context.history) <= self.parameters.period
        ):
            return None
        closes = tuple(bar.close for bar in context.history[-self.parameters.period - 1 :])
        current = bollinger_bands(closes[1:], self.parameters.deviations)
        close = closes[-1]
        intent: OrderIntent | None
        if context.position is not None:
            target = (
                self._entry_middle if self.parameters.exit_middle == "fixed" else current.middle
            )
            if target is None:
                raise ValueError("Fixed-middle exit requires this strategy's entry signal")
            reached = (
                close >= target if context.position.side is PositionSide.LONG else close <= target
            )
            if not reached or not self._allow_center_exit(context, close):
                return None
            intent = OrderIntent(SignalAction.CLOSE)
        else:
            intent = self._entry(closes, current, context.direction_mode)
            self._entry_middle = current.middle if intent is not None else None
        if intent is not None:
            self.signal_bands[context.time] = current
        return intent

    def _allow_center_exit(self, context: StrategyContext, close: Decimal) -> bool:
        return True

    def diagnostics(self) -> StrategyDiagnostics:
        return StrategyDiagnostics(
            signal_bands=tuple(
                BandSnapshot(time=time, middle=bands.middle, lower=bands.lower, upper=bands.upper)
                for time, bands in sorted(self.signal_bands.items())
            )
        )

    def _entry(
        self, closes: tuple[Decimal, ...], current: Bands, mode: DirectionMode
    ) -> OrderIntent | None:
        if current.lower == current.upper or current.lower < closes[-1] < current.upper:
            return None
        previous = bollinger_bands(closes[:-1], self.parameters.deviations)
        return directional_intent(
            bullish=mode is not DirectionMode.SHORT_ONLY
            and closes[-2] > previous.lower
            and closes[-1] <= current.lower,
            bearish=mode is not DirectionMode.LONG_ONLY
            and closes[-2] < previous.upper
            and closes[-1] >= current.upper,
            mode=mode,
        )
