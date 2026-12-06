"""Selectable reentry lock sides and optional asymmetric long/short protection."""

from typing import Literal

from guardrails.enums import PositionSide
from guardrails.models import BacktestConfig, Record
from guardrails.types import RiskPercent
from strategies.base import Protection
from strategies.common import RiskRule
from strategies.rsi_macd.v1 import CombinedParameters
from strategies.rsi_macd.v4 import RSIMACDv4


class SideProtection(Record):
    stop_loss_pct: RiskPercent
    take_profit_pct: RiskPercent


class DirectionalProtection(Record):
    long: SideProtection
    short: SideProtection


class CombinedV5Parameters(CombinedParameters):
    reentry_lock: Literal["none", "short_only", "long_only", "both"] = "short_only"
    directional_protection: DirectionalProtection | None = None


class RSIMACDv5(RSIMACDv4):
    strategy_version = "v5"
    parameters: CombinedV5Parameters

    def __init__(self, parameters: CombinedV5Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else CombinedV5Parameters())
        self.risk_rule: RiskRule = (
            "none" if self.parameters.directional_protection is not None else "sl_optional_tp"
        )

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        lock = self.parameters.reentry_lock
        if (
            lock == "both"
            or (lock == "long_only" and side is PositionSide.LONG)
            or (lock == "short_only" and side is PositionSide.SHORT)
        ):
            super().on_risk_exit(side, reason)

    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection:
        directional = self.parameters.directional_protection
        if directional is None:
            return Protection(config.stop_loss_pct, config.take_profit_pct)
        selected = directional.long if side is PositionSide.LONG else directional.short
        return Protection(selected.stop_loss_pct, selected.take_profit_pct)
