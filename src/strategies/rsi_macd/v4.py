"""BTC perpetual variant locking each side after SL/TP until RSI resets."""

from decimal import Decimal

from guardrails.enums import MarketType, PositionSide
from guardrails.models import BacktestConfig, Record
from guardrails.types import RiskPercent
from indicators.macd import MACDValue
from strategies.base import Protection
from strategies.common import RiskRule
from strategies.rsi_macd.v1 import CombinedParameters, RSIMACDv1


class SideProtection(Record):
    stop_loss_pct: RiskPercent
    take_profit_pct: RiskPercent


class DirectionalProtection(Record):
    long: SideProtection
    short: SideProtection


class CombinedV4Parameters(CombinedParameters):
    directional_protection: DirectionalProtection | None = None


class RSIMACDv4(RSIMACDv1):
    strategy_version = "v4"
    risk_rule: RiskRule = "sl_optional_tp"
    parameters: CombinedV4Parameters

    def __init__(self, parameters: CombinedV4Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else CombinedV4Parameters())
        self.risk_rule = (
            "none" if self.parameters.directional_protection is not None else "sl_optional_tp"
        )
        self._locked_sides: set[PositionSide] = set()

    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection:
        directional = self.parameters.directional_protection
        if directional is None:
            return Protection(config.stop_loss_pct, config.take_profit_pct)
        selected = directional.long if side is PositionSide.LONG else directional.short
        return Protection(selected.stop_loss_pct, selected.take_profit_pct)

    def validate_config(self, config: BacktestConfig) -> None:
        super().validate_config(config)
        if config.market_type is not MarketType.PERPETUAL:
            raise ValueError("Combined v4-v6 require BTC perpetual 1h")

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        if reason in ("stop_loss", "take_profit"):
            self._locked_sides.add(side)

    def _entries(self, rsi: Decimal, macd: MACDValue) -> tuple[bool, bool]:
        if rsi >= self.parameters.lower:
            self._locked_sides.discard(PositionSide.LONG)
        if rsi <= self.parameters.upper:
            self._locked_sides.discard(PositionSide.SHORT)
        long, short = super()._entries(rsi, macd)
        return (
            long and PositionSide.LONG not in self._locked_sides,
            short and PositionSide.SHORT not in self._locked_sides,
        )
