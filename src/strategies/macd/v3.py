"""MACD crossings plus fixed SL/TP, without a post-exit lock."""

from strategies.common import RiskRule
from strategies.macd.v1 import MACDv1


class MACDv3(MACDv1):
    strategy_version = "v3"
    risk_rule: RiskRule = "sl_tp"
