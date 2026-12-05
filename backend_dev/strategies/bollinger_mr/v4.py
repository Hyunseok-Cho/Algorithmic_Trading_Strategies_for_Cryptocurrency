"""V3 signals with an entry-price stop on shorts."""

from decimal import Decimal, InvalidOperation

from trading_lab.domain.enums import SignalAction

from backend_dev.strategies.bollinger_mr.v3 import UserStrategy as BollingerV3


class UserStrategy(BollingerV3):
    strategy_version = "v4"

    def __init__(self, period=20, deviations="2", *, short_stop_loss_pct, short_skip_signals=0):
        super().__init__(period, deviations)
        try:
            stop = Decimal(str(short_stop_loss_pct))
        except InvalidOperation:
            raise ValueError("short_stop_loss_pct must be numeric") from None
        if not stop.is_finite() or not 0 < stop < 100:
            raise ValueError("short_stop_loss_pct must be in (0, 100)")
        self.short_stop_loss_pct = stop
        self.parameters["short_stop_loss_pct"] = str(stop)
        if type(short_skip_signals) is not int or short_skip_signals < 0:
            raise ValueError("short_skip_signals must be a nonnegative integer")
        self.short_skip_signals = short_skip_signals
        self.parameters["short_skip_signals"] = short_skip_signals
        self.remaining_short_skips = 0
        self.skipped_short_signals = 0
        self.short_stop_events = 0

    def on_risk_exit(self, side, reason):
        if side == "short" and reason == "stop_loss":
            self.remaining_short_skips = self.short_skip_signals
            self.short_stop_events += 1

    def _entry(self, closes, current, mode):
        intent = super()._entry(closes, current, mode)
        if (
            intent is not None
            and intent.action is SignalAction.TARGET_SHORT
            and self.remaining_short_skips > 0
        ):
            self.remaining_short_skips -= 1
            self.skipped_short_signals += 1
            return None
        return intent
