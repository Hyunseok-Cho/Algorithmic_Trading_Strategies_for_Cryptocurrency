"""Selectable reentry lock sides and optional asymmetric long/short protection."""

from typing import Literal

from guardrails.enums import PositionSide
from strategies.rsi_macd.v4 import CombinedV4Parameters, RSIMACDv4
from strategies.rsi_macd.v4 import DirectionalProtection as DirectionalProtection
from strategies.rsi_macd.v4 import SideProtection as SideProtection


class CombinedV5Parameters(CombinedV4Parameters):
    reentry_lock: Literal["none", "short_only", "long_only", "both"] = "short_only"


class RSIMACDv5(RSIMACDv4):
    strategy_version = "v5"
    parameters: CombinedV5Parameters

    def __init__(self, parameters: CombinedV5Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else CombinedV5Parameters())

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        lock = self.parameters.reentry_lock
        if (
            lock == "both"
            or (lock == "long_only" and side is PositionSide.LONG)
            or (lock == "short_only" and side is PositionSide.SHORT)
        ):
            super().on_risk_exit(side, reason)
