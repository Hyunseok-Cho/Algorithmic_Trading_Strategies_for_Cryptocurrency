"""MACD crossings plus fixed SL; TP is disabled."""

from strategies.common import RiskRule
from strategies.macd.v1 import MACDv1


class MACDv2(MACDv1):
    strategy_version = "v2"
    risk_rule: RiskRule = "sl"
