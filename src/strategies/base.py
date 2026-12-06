"""Read-only completed history and intent contracts; no execution/accounting logic."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol, overload

from guardrails.enums import DirectionMode, PositionSide, SignalAction
from guardrails.models import BacktestConfig, Candle


class History(Sequence[Candle]):
    def __init__(self, bars: tuple[Candle, ...], stop: int) -> None:
        if type(stop) is not int or not 0 <= stop <= len(bars):
            raise ValueError("Invalid completed-history boundary")
        self.__bars, self.__stop = bars, stop

    def __len__(self) -> int:
        return self.__stop

    @overload
    def __getitem__(self, index: int) -> Candle: ...
    @overload
    def __getitem__(self, index: slice) -> tuple[Candle, ...]: ...
    def __getitem__(self, index: int | slice) -> Candle | tuple[Candle, ...]:
        if isinstance(index, slice):
            return tuple(self.__bars[i] for i in range(*index.indices(self.__stop)))
        if index < 0:
            index += self.__stop
        if not 0 <= index < self.__stop:
            raise IndexError("History exposes completed candles only")
        return self.__bars[index]


@dataclass(frozen=True, slots=True)
class OrderIntent:
    action: SignalAction
    fraction: Decimal = Decimal(1)

    def __post_init__(self) -> None:
        if not isinstance(self.action, SignalAction):
            raise ValueError("Expected SignalAction")
        if (
            not isinstance(self.fraction, Decimal)
            or not self.fraction.is_finite()
            or not 0 < self.fraction <= 1
        ):
            raise ValueError("fraction must be a finite Decimal in (0, 1]")
        if self.action is not SignalAction.CLOSE and self.fraction != 1:
            raise ValueError("Only CLOSE permits partial quantities")


@dataclass(frozen=True, slots=True)
class PositionView:
    side: PositionSide
    quantity: Decimal
    entry_price: Decimal
    entry_time: datetime


@dataclass(frozen=True, slots=True)
class StrategyContext:
    time: datetime
    history: History
    equity: Decimal
    cash: Decimal
    position: PositionView | None
    trading_enabled: bool
    direction_mode: DirectionMode


class Strategy(Protocol):
    required_warmup_bars: int

    def validate_config(self, config: BacktestConfig) -> None: ...
    def on_bar(self, context: StrategyContext) -> OrderIntent | None: ...
