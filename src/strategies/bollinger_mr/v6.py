"""V3 long entries with a long stop, skipped reentries and 1x matched sizing."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from guardrails.enums import DirectionMode, PositionSide, SignalAction
from guardrails.models import BacktestConfig, StrategyDiagnostics
from guardrails.types import RiskPercent
from indicators.bollinger import Bands
from strategies.base import OrderIntent, Protection
from strategies.bollinger_mr.v3 import BollingerV3, BollingerV3Parameters
from strategies.common import matched_allocation_pct, matched_config


class BollingerV6Parameters(BollingerV3Parameters):
    long_stop_loss_pct: RiskPercent = Decimal("8")
    long_skip_signals: Annotated[int, Field(strict=True, ge=0)] = 2


class BollingerV6(BollingerV3):
    strategy_version = "v6"
    parameters: BollingerV6Parameters

    def __init__(self, parameters: BollingerV6Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else BollingerV6Parameters())
        self.remaining_long_skips = 0
        self.skipped_long_signals = 0
        self.long_stop_events = 0

    def effective_config(self, config: BacktestConfig) -> BacktestConfig:
        return matched_config(config)

    def validate_config(self, config: BacktestConfig) -> None:
        super().validate_config(config)
        if config.direction_mode is not DirectionMode.LONG_ONLY:
            raise ValueError("Bollinger v6 requires long_only")
        if config.allocation_pct != matched_allocation_pct(config):
            raise ValueError("Bollinger v6 requires fee-adjusted 1x allocation")

    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection:
        return Protection(self.parameters.long_stop_loss_pct if side is PositionSide.LONG else None)

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        if side is PositionSide.LONG and reason == "stop_loss":
            self.remaining_long_skips = self.parameters.long_skip_signals
            self.long_stop_events += 1

    def diagnostics(self) -> StrategyDiagnostics:
        previous = super().diagnostics()
        return previous.model_copy(
            update={
                "counters": previous.counters
                | {
                    "skipped_long_signals": self.skipped_long_signals,
                    "long_stop_events": self.long_stop_events,
                    "remaining_long_skips": self.remaining_long_skips,
                }
            }
        )

    def _entry(
        self, closes: tuple[Decimal, ...], current: Bands, mode: DirectionMode
    ) -> OrderIntent | None:
        intent = super()._entry(closes, current, mode)
        if (
            intent is not None
            and intent.action is SignalAction.TARGET_LONG
            and self.remaining_long_skips > 0
        ):
            self.remaining_long_skips -= 1
            self.skipped_long_signals += 1
            return None
        return intent
