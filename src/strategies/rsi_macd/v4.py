"""BTC perpetual variant locking each side after SL/TP until RSI resets."""

from decimal import Decimal

from guardrails.enums import MarketType, PositionSide
from guardrails.models import BacktestConfig
from indicators.macd import MACDValue
from strategies.common import RiskRule
from strategies.rsi_macd.v1 import CombinedParameters, RSIMACDv1


class RSIMACDv4(RSIMACDv1):
    strategy_version = "v4"
    risk_rule: RiskRule = "sl_optional_tp"

    def __init__(self, parameters: CombinedParameters | None = None) -> None:
        super().__init__(parameters)
        self._locked_sides: set[PositionSide] = set()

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
