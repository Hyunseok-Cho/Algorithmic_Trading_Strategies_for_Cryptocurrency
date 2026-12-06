"""Explicit migration registry: RSI v1 is the only implemented production strategy."""

from guardrails.enums import StrategyId
from guardrails.models import BacktestConfig
from strategies.base import Strategy
from strategies.rsi.v1.strategy import RSIParameters, RSIv1


def create_strategy(config: BacktestConfig) -> Strategy:
    if config.strategy_id is StrategyId.RSI and config.strategy_version == "v1":
        return RSIv1(RSIParameters.model_validate(config.strategy_parameters))
    raise ValueError(f"Strategy not migrated: {config.strategy_id}/{config.strategy_version}")
