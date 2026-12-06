"""Delay dynamic middle-band exits while estimated net PnL remains negative."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from guardrails.enums import PositionSide
from guardrails.models import BacktestConfig, StrategyDiagnostics
from strategies.base import StrategyContext
from strategies.bollinger_mr.v1 import BollingerParameters, BollingerV1


class BollingerV2Parameters(BollingerParameters):
    exit_middle: Literal["dynamic"] = "dynamic"


class BollingerV2(BollingerV1):
    strategy_version = "v2"
    parameters: BollingerV2Parameters

    def __init__(self, parameters: BollingerV2Parameters | None = None) -> None:
        super().__init__(parameters if parameters is not None else BollingerV2Parameters())
        self.deferred_entries: set[datetime] = set()
        self.deferred_signals = 0
        self._config: BacktestConfig | None = None

    def validate_config(self, config: BacktestConfig) -> None:
        super().validate_config(config)
        self._config = config

    def diagnostics(self) -> StrategyDiagnostics:
        previous = super().diagnostics()
        return previous.model_copy(
            update={
                "counters": previous.counters
                | {
                    "deferred_center_signals": self.deferred_signals,
                    "trades_with_deferred_exit": len(self.deferred_entries),
                },
                "deferred_entry_times": tuple(sorted(self.deferred_entries)),
            }
        )

    def _allow_center_exit(self, context: StrategyContext, close: Decimal) -> bool:
        # Import at evaluation time to avoid an engine -> registry -> strategy cycle.
        from engine.accounting import money, price_pnl
        from engine.execution import execution_price

        position, config = context.position, self._config
        if position is None or config is None:
            raise ValueError("Center-exit estimation requires validated config and a position")
        fill = execution_price(
            close, buy=position.side is PositionSide.SHORT, slippage_bps=config.slippage_bps
        )
        exit_fee = money(position.quantity * fill * config.fee_rate_close)
        net = (
            price_pnl(position.side, position.quantity, position.entry_price, fill)
            - position.fees
            - exit_fee
            + position.funding
        )
        if net >= 0:
            return True
        self.deferred_entries.add(position.entry_time)
        self.deferred_signals += 1
        return False
