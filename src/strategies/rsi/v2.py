"""RSI V1 threshold signals with an engine-managed fixed stop loss."""

from strategies.common import RiskRule
from strategies.rsi.v1 import RSIv1


class RSIv2(RSIv1):
    strategy_version = "v2"
    risk_rule: RiskRule = "sl"
