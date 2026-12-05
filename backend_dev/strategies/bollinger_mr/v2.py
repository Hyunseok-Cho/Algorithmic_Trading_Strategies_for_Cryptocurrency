"""Require nonnegative estimated net P&L at a dynamic center exit signal."""

from trading_lab.backtesting.accounting import money, price_pnl
from trading_lab.backtesting.execution import execution_price

from backend_dev.strategies.bollinger_mr.v1 import UserStrategy as BollingerV1


class UserStrategy(BollingerV1):
    strategy_version = "v2"

    def __init__(self, period=20, deviations="2"):
        super().__init__(period, deviations)
        self.deferred_entries = set()
        self.deferred_signals = 0

    def validate_request(self, request):
        super().validate_request(request)
        self.request = request

    def _allow_center_exit(self, context, close):
        position = context.position
        fill = execution_price(
            close, buy=position.side == "short", slippage_bps=self.request.slippage_bps
        )
        exit_fee = money(position.quantity * fill * self.request.fee_rate_close)
        net = (
            price_pnl(position.side, position.quantity, position.entry_price, fill)
            - position.fees - exit_fee + position.funding
        )
        if net >= 0:
            return True
        self.deferred_entries.add(position.entry_time)
        self.deferred_signals += 1
        return False
