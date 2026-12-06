"""Read-only completed history and intent contracts; no execution/accounting logic."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol, overload, runtime_checkable

from guardrails.enums import DirectionMode, PositionSide, SignalAction
from guardrails.models import BacktestConfig, Candle, Record, StrategyDiagnostics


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
    fees: Decimal = Decimal(0)
    funding: Decimal = Decimal(0)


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


@dataclass(frozen=True, slots=True)
class Protection:
    stop_loss_pct: Decimal | None = None
    take_profit_pct: Decimal | None = None

    def __post_init__(self) -> None:
        for value in (self.stop_loss_pct, self.take_profit_pct):
            if value is not None and (
                not isinstance(value, Decimal) or not value.is_finite() or not 0 < value < 100
            ):
                raise ValueError("Protection percentages must be finite Decimals in (0, 100)")


@runtime_checkable
class ProtectionProvider(Protocol):
    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection: ...


@runtime_checkable
class RiskExitListener(Protocol):
    def on_risk_exit(self, side: PositionSide, reason: str) -> None: ...


@runtime_checkable
class ConfigTransformer(Protocol):
    def effective_config(self, config: BacktestConfig) -> BacktestConfig: ...


@runtime_checkable
class ParameterizedStrategy(Protocol):
    @property
    def parameters(self) -> Record: ...


@runtime_checkable
class DiagnosticsProvider(Protocol):
    def diagnostics(self) -> StrategyDiagnostics: ...
