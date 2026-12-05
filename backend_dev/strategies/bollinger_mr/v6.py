"""V3 long signals, protective long SL, skipped reentries, and V5 sizing."""

from decimal import Decimal, InvalidOperation

from trading_lab.domain.enums import DirectionMode, SignalAction

from backend_dev.strategies.bollinger_mr.v3 import UserStrategy as BollingerV3
from backend_dev.strategies.rsi_macd.v6 import matched_allocation_pct


class UserStrategy(BollingerV3):
    strategy_version = "v6"

    def __init__(self, period=20, deviations="2", long_stop_loss_pct="8", long_skip_signals=2):
        super().__init__(period, deviations)
        try:
            stop = Decimal(str(long_stop_loss_pct))
        except InvalidOperation:
            raise ValueError("long_stop_loss_pct must be numeric") from None
        if not stop.is_finite() or not 0 < stop < 100:
            raise ValueError("long_stop_loss_pct must be in (0, 100)")
        if type(long_skip_signals) is not int or long_skip_signals < 0:
            raise ValueError("long_skip_signals must be a nonnegative integer")
        self.long_stop_loss_pct = stop
        self.long_skip_signals = long_skip_signals
        self.remaining_long_skips = 0
        self.skipped_long_signals = 0
        self.long_stop_events = 0
        self.parameters.update(long_stop_loss_pct=str(stop), long_skip_signals=long_skip_signals)

    def effective_request(self, request):
        return request.model_copy(update={"allocation_pct": matched_allocation_pct(request)})

    def validate_request(self, request):
        super().validate_request(request)
        if request.direction_mode is not DirectionMode.LONG_ONLY:
            raise ValueError("Bollinger v6 requires long_only")
        if request.allocation_pct != matched_allocation_pct(request):
            raise ValueError("Bollinger v6 requires the fee-adjusted 1x allocation")

    def on_risk_exit(self, side, reason):
        if side == "long" and reason == "stop_loss":
            self.remaining_long_skips = self.long_skip_signals
            self.long_stop_events += 1

    def _entry(self, closes, current, mode):
        intent = super()._entry(closes, current, mode)
        if (
            intent is not None
            and intent.action is SignalAction.TARGET_LONG
            and self.remaining_long_skips > 0
        ):
            self.remaining_long_skips -= 1
            self.skipped_long_signals += 1
            return None
        return intent
