"""Close-confirmed N-bar entry and M-bar exit, executed next open."""

from trading_lab.domain.enums import DirectionMode, SignalAction
from trading_lab.strategies.base import OrderIntent

from backend_dev.indicators.donchian import donchian_channel


class UserStrategy:
    strategy_version = "v1"

    def __init__(self, entry_period=20, exit_period=10):
        for name, value in (("entry_period", entry_period), ("exit_period", exit_period)):
            if type(value) is not int or not 1 <= value <= 10000:
                raise ValueError(f"{name} must be an integer in [1, 10000]")
        self.entry_period = entry_period
        self.exit_period = exit_period
        self.required_warmup_bars = max(entry_period, exit_period)
        self.parameters = {"entry_period": entry_period, "exit_period": exit_period}
        self._last_bar_time = None

    def validate_request(self, request):
        if request.strategy_id != "donchian" or request.strategy_version != self.strategy_version:
            raise ValueError("Donchian v1 requires donchian/v1")
        if request.stop_loss_pct is not None or request.take_profit_pct is not None:
            raise ValueError("Donchian v1 requires TP/SL to be null")
        if request.warmup_bars < self.required_warmup_bars:
            raise ValueError(f"warmup_bars must be >= {self.required_warmup_bars}")

    def on_bar(self, context):
        if not context.history:
            return None
        bar = context.history[-1]
        if self._last_bar_time is not None and bar.open_time <= self._last_bar_time:
            return None
        self._last_bar_time = bar.open_time
        if not context.trading_enabled or len(context.history) <= self.required_warmup_bars:
            return None
        # Both windows end at t-1: current high/low cannot move the threshold.
        if context.position is not None:
            channel = donchian_channel(context.history[-self.exit_period - 1 : -1])
            should_exit = (
                bar.close < channel.lower
                if context.position.side == "long"
                else bar.close > channel.upper
            )
            return OrderIntent(SignalAction.CLOSE) if should_exit else None
        channel = donchian_channel(context.history[-self.entry_period - 1 : -1])
        if bar.close > channel.upper and context.direction_mode is not DirectionMode.SHORT_ONLY:
            return OrderIntent(SignalAction.TARGET_LONG)
        if bar.close < channel.lower and context.direction_mode is not DirectionMode.LONG_ONLY:
            return OrderIntent(SignalAction.TARGET_SHORT)
        return None
