"""V5 decisions with entry notional matched to the fee-adjusted 1x baseline."""

from guardrails.models import BacktestConfig
from strategies.common import matched_allocation_pct, matched_config
from strategies.rsi_macd.v5 import RSIMACDv5


class RSIMACDv6(RSIMACDv5):
    strategy_version = "v6"

    def effective_config(self, config: BacktestConfig) -> BacktestConfig:
        return matched_config(config)

    def validate_config(self, config: BacktestConfig) -> None:
        super().validate_config(config)
        if config.allocation_pct != matched_allocation_pct(config):
            raise ValueError("Combined v6 requires fee-adjusted 1x allocation")
