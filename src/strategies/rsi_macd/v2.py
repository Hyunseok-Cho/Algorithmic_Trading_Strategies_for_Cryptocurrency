"""MACD-filtered RSI plus SL, without TP or a reentry lock."""

from strategies.common import RiskRule
from strategies.rsi_macd.v1 import RSIMACDv1


class RSIMACDv2(RSIMACDv1):
    strategy_version = "v2"
    risk_rule: RiskRule = "sl"
