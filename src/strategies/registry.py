"""Explicit, typed factories for all migrated strategy versions."""

from collections.abc import Callable

from guardrails.enums import StrategyId
from guardrails.models import BacktestConfig, Record
from strategies.base import Strategy
from strategies.bollinger_mr.v1 import BollingerParameters, BollingerV1
from strategies.bollinger_mr.v2 import BollingerV2, BollingerV2Parameters
from strategies.bollinger_mr.v3 import BollingerV3, BollingerV3Parameters
from strategies.bollinger_mr.v4 import BollingerV4, BollingerV4Parameters
from strategies.bollinger_mr.v5 import BollingerV5
from strategies.bollinger_mr.v6 import BollingerV6, BollingerV6Parameters
from strategies.macd.v1 import MACDParameters, MACDv1
from strategies.macd.v2 import MACDv2
from strategies.macd.v3 import MACDv3
from strategies.rsi.v1 import RSIParameters, RSIv1
from strategies.rsi.v2 import RSIv2
from strategies.rsi.v3 import RSIv3
from strategies.rsi_macd.v1 import CombinedParameters, RSIMACDv1
from strategies.rsi_macd.v2 import RSIMACDv2
from strategies.rsi_macd.v3 import RSIMACDv3
from strategies.rsi_macd.v4 import CombinedV4Parameters, RSIMACDv4
from strategies.rsi_macd.v5 import CombinedV5Parameters, RSIMACDv5
from strategies.rsi_macd.v6 import RSIMACDv6


def _factory[P: Record](
    constructor: Callable[[P], Strategy], parameters: type[P]
) -> Callable[[BacktestConfig], Strategy]:
    return lambda config: constructor(parameters.model_validate(config.strategy_parameters))


FACTORIES: dict[tuple[StrategyId, str], Callable[[BacktestConfig], Strategy]] = {
    (StrategyId.RSI, "v1"): _factory(RSIv1, RSIParameters),
    (StrategyId.RSI, "v2"): _factory(RSIv2, RSIParameters),
    (StrategyId.RSI, "v3"): _factory(RSIv3, RSIParameters),
    (StrategyId.MACD, "v1"): _factory(MACDv1, MACDParameters),
    (StrategyId.MACD, "v2"): _factory(MACDv2, MACDParameters),
    (StrategyId.MACD, "v3"): _factory(MACDv3, MACDParameters),
    (StrategyId.RSI_MACD, "v1"): _factory(RSIMACDv1, CombinedParameters),
    (StrategyId.RSI_MACD, "v2"): _factory(RSIMACDv2, CombinedParameters),
    (StrategyId.RSI_MACD, "v3"): _factory(RSIMACDv3, CombinedParameters),
    (StrategyId.RSI_MACD, "v4"): _factory(RSIMACDv4, CombinedV4Parameters),
    (StrategyId.RSI_MACD, "v5"): _factory(RSIMACDv5, CombinedV5Parameters),
    (StrategyId.RSI_MACD, "v6"): _factory(RSIMACDv6, CombinedV5Parameters),
    (StrategyId.BOLLINGER_MR, "v1"): _factory(BollingerV1, BollingerParameters),
    (StrategyId.BOLLINGER_MR, "v2"): _factory(BollingerV2, BollingerV2Parameters),
    (StrategyId.BOLLINGER_MR, "v3"): _factory(BollingerV3, BollingerV3Parameters),
    (StrategyId.BOLLINGER_MR, "v4"): _factory(BollingerV4, BollingerV4Parameters),
    (StrategyId.BOLLINGER_MR, "v5"): _factory(BollingerV5, BollingerV4Parameters),
    (StrategyId.BOLLINGER_MR, "v6"): _factory(BollingerV6, BollingerV6Parameters),
}


def create_strategy(config: BacktestConfig) -> Strategy:
    try:
        factory = FACTORIES[config.strategy_id, config.strategy_version]
    except KeyError:
        raise ValueError(
            f"Unsupported strategy: {config.strategy_id}/{config.strategy_version}"
        ) from None
    return factory(config)
