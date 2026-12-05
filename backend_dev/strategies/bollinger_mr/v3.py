"""Enter on a return inside the outer band and retain V2 exits."""

from trading_lab.domain.enums import DirectionMode
from trading_lab.strategies.position_policy import directional_intent

from backend_dev.indicators.bollinger import bollinger_bands
from backend_dev.strategies.bollinger_mr.v2 import UserStrategy as BollingerV2


class UserStrategy(BollingerV2):
    strategy_version = "v3"

    def __init__(self, period=20, deviations="2", short_exit_at_middle=False):
        super().__init__(period, deviations)
        if not isinstance(short_exit_at_middle, bool):
            raise ValueError("short_exit_at_middle must be a boolean")
        self.short_exit_at_middle = short_exit_at_middle
        if short_exit_at_middle:
            self.parameters["short_exit_at_middle"] = True

    def _allow_center_exit(self, context, close):
        if self.short_exit_at_middle and context.position.side == "short":
            return True
        return super()._allow_center_exit(context, close)

    def _entry(self, closes, current, mode):
        close = closes[-1]
        if not current.lower < close < current.upper or close == current.middle:
            return None
        previous = bollinger_bands(closes[:-1], self.deviations)
        if previous.lower == previous.upper:
            return None
        return directional_intent(
            bullish=(
                mode is not DirectionMode.SHORT_ONLY
                and closes[-2] <= previous.lower
                and close < current.middle
            ),
            bearish=(
                mode is not DirectionMode.LONG_ONLY
                and closes[-2] >= previous.upper
                and close > current.middle
            ),
            mode=mode,
        )
