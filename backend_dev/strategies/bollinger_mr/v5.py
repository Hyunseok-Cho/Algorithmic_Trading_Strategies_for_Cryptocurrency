"""V4 signals with fee-adjusted sizing matched to the 1x notional."""

from backend_dev.strategies.bollinger_mr.v4 import UserStrategy as BollingerV4
from backend_dev.strategies.rsi_macd.v6 import matched_allocation_pct


class UserStrategy(BollingerV4):
    strategy_version = "v5"

    def effective_request(self, request):
        return request.model_copy(update={"allocation_pct": matched_allocation_pct(request)})

    def validate_request(self, request):
        super().validate_request(request)
        if request.allocation_pct != matched_allocation_pct(request):
            raise ValueError("Bollinger v5 requires the fee-adjusted 1x allocation")
