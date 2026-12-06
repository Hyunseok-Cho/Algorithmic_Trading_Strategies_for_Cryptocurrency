"""V4 signals and short stop with fee-adjusted 1x matched sizing."""

from guardrails.models import BacktestConfig
from strategies.bollinger_mr.v4 import BollingerV4
from strategies.common import matched_allocation_pct, matched_config


class BollingerV5(BollingerV4):
    strategy_version = "v5"

    def effective_config(self, config: BacktestConfig) -> BacktestConfig:
        return matched_config(config)

    def validate_config(self, config: BacktestConfig) -> None:
        super().validate_config(config)
        if config.allocation_pct != matched_allocation_pct(config):
            raise ValueError("Bollinger v5 requires fee-adjusted 1x allocation")
