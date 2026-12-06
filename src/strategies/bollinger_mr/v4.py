"""V3 entries with a short-only fixed stop and skipped fresh short signals."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from guardrails.enums import DirectionMode, PositionSide, SignalAction
from guardrails.models import BacktestConfig, StrategyDiagnostics
from guardrails.types import RiskPercent
from indicators.bollinger import Bands
from strategies.base import OrderIntent, Protection
from strategies.bollinger_mr.v3 import BollingerV3, BollingerV3Parameters


class BollingerV4Parameters(BollingerV3Parameters):
    short_stop_loss_pct: RiskPercent
    short_skip_signals: Annotated[int, Field(strict=True, ge=0)] = 0


class BollingerV4(BollingerV3):
    strategy_version = "v4"
    parameters: BollingerV4Parameters

    def __init__(self, parameters: BollingerV4Parameters) -> None:
        super().__init__(parameters)
        self.remaining_short_skips = 0
        self.skipped_short_signals = 0
        self.short_stop_events = 0

    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection:
        return Protection(
            self.parameters.short_stop_loss_pct if side is PositionSide.SHORT else None
        )

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        if side is PositionSide.SHORT and reason == "stop_loss":
            self.remaining_short_skips = self.parameters.short_skip_signals
            self.short_stop_events += 1

    def diagnostics(self) -> StrategyDiagnostics:
        previous = super().diagnostics()
        return previous.model_copy(
            update={
                "counters": previous.counters
                | {
                    "skipped_short_signals": self.skipped_short_signals,
                    "short_stop_events": self.short_stop_events,
                    "remaining_short_skips": self.remaining_short_skips,
                }
            }
        )

    def _entry(
        self, closes: tuple[Decimal, ...], current: Bands, mode: DirectionMode
    ) -> OrderIntent | None:
        intent = super()._entry(closes, current, mode)
        if (
            intent is not None
            and intent.action is SignalAction.TARGET_SHORT
            and self.remaining_short_skips > 0
        ):
            self.remaining_short_skips -= 1
            self.skipped_short_signals += 1
            return None
        return intent
