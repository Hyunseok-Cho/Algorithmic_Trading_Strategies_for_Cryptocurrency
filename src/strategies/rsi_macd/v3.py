"""MACD-filtered RSI plus SL/TP, without a reentry lock."""

from strategies.common import RiskRule
from strategies.rsi_macd.v1 import RSIMACDv1


class RSIMACDv3(RSIMACDv1):
    strategy_version = "v3"
    risk_rule: RiskRule = "sl_tp"
