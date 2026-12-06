"""RSI V1 threshold signals with fixed SL/TP and no reentry lock."""

from strategies.common import RiskRule
from strategies.rsi.v1 import RSIv1


class RSIv3(RSIv1):
    strategy_version = "v3"
    risk_rule: RiskRule = "sl_tp"
