"""Deterministic engine inputs and test-only strategies; no exchange or database."""

from decimal import Decimal
from typing import Any

from data.validation import HOUR
from guardrails.enums import SignalAction
from guardrails.models import BacktestConfig, Candle
from strategies.base import OrderIntent, StrategyContext
from tests.fixtures.market_data import START


def candles(prices: list[int], *, opens: list[int] | None = None) -> list[Candle]:
    opens = prices if opens is None else opens
    return [
        Candle(
            time=START + i * HOUR,
            open=Decimal(op),
            close=Decimal(close),
            high=Decimal(max(op, close)),
            low=Decimal(min(op, close)),
            volume=Decimal(1),
        )
        for i, (op, close) in enumerate(zip(opens, prices, strict=True))
    ]


def config(count: int, **changes: Any) -> BacktestConfig:
    # Scripted engine tests use MACD as an identity label and provide their own strategy.
    return BacktestConfig.model_validate(
        dict(
            market_type="spot",
            symbol="BTC/USDT",
            start_time=START,
            end_time=START + count * HOUR,
            strategy_id="macd",
            strategy_version="v1",
            initial_capital="1000",
            fee_rate_open="0",
            fee_rate_close="0",
            slippage_bps="0",
            funding_mode="assume_zero",
        )
        | changes
    )


def perpetual(count: int, **changes: Any) -> BacktestConfig:
    return config(
        count,
        **(
            {"market_type": "perpetual", "symbol": "BTC/USDT:USDT", "direction_mode": "long_short"}
            | changes
        ),
    )


class Scripted:
    required_warmup_bars = 0

    def __init__(self, plan: dict[int, SignalAction | OrderIntent]) -> None:
        self.plan = plan
        self.contexts: list[StrategyContext] = []

    def validate_config(self, request: BacktestConfig) -> None:
        pass

    def on_bar(self, context: StrategyContext) -> OrderIntent | None:
        self.contexts.append(context)
        if not context.trading_enabled:
            return None
        value = self.plan.get(len(context.history) - 1)
        return OrderIntent(value) if isinstance(value, SignalAction) else value
