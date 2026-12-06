"""Return-inside-band entries retaining the V2 estimated-net exit filter."""

from decimal import Decimal

from pydantic import StrictBool

from guardrails.enums import DirectionMode, PositionSide
from indicators.bollinger import Bands, bollinger_bands
from strategies.base import OrderIntent, StrategyContext
from strategies.bollinger_mr.v2 import BollingerV2, BollingerV2Parameters
from strategies.common import directional_intent


class BollingerV3Parameters(BollingerV2Parameters):
    short_exit_at_middle: StrictBool = False


class BollingerV3(BollingerV2):
    strategy_version = "v3"
    parameters: BollingerV3Parameters

    def __init__(self, parameters: BollingerV3Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else BollingerV3Parameters())

    def _allow_center_exit(self, context: StrategyContext, close: Decimal) -> bool:
        if (
            self.parameters.short_exit_at_middle
            and context.position is not None
            and context.position.side is PositionSide.SHORT
        ):
            return True
        return super()._allow_center_exit(context, close)

    def _entry(
        self, closes: tuple[Decimal, ...], current: Bands, mode: DirectionMode
    ) -> OrderIntent | None:
        close = closes[-1]
        if not current.lower < close < current.upper or close == current.middle:
            return None
        previous = bollinger_bands(closes[:-1], self.parameters.deviations)
        if previous.lower == previous.upper:
            return None
        return directional_intent(
            bullish=mode is not DirectionMode.SHORT_ONLY
            and closes[-2] <= previous.lower
            and close < current.middle,
            bearish=mode is not DirectionMode.LONG_ONLY
            and closes[-2] >= previous.upper
            and close > current.middle,
            mode=mode,
        )
