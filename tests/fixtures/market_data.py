from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from data.validation import HOUR
from guardrails.enums import Symbol
from guardrails.models import Candle, FundingRate

START = datetime(2024, 1, 1, tzinfo=UTC)


def candle(hour: int, close: str = "100") -> Candle:
    return Candle(
        time=START + hour * HOUR,
        open=Decimal("100"),
        high=Decimal("110"),
        low=Decimal("90"),
        close=Decimal(close),
        volume=Decimal("1.234567890123456789"),
    )


def rate(hour: int, value: str = "-0.0001") -> FundingRate:
    return FundingRate(time=START + hour * HOUR, rate=Decimal(value), source="fixture")


class MemoryRepository:
    def __init__(self) -> None:
        self.saved_candles: dict[tuple[Symbol, datetime], Candle] = {}
        self.saved_funding: dict[tuple[Symbol, datetime], FundingRate] = {}

    def store_candles(self, symbol: Symbol, candles: Sequence[Candle]) -> int:
        self.saved_candles.update({(symbol, c.time): c for c in candles})
        return len(candles)

    def store_funding(self, symbol: Symbol, rates: Sequence[FundingRate]) -> int:
        self.saved_funding.update({(symbol, r.time): r for r in rates})
        return len(rates)

    def candles(self, symbol: Symbol, start: datetime, end: datetime) -> list[Candle]:
        return sorted(
            [c for (s, t), c in self.saved_candles.items() if s is symbol and start <= t < end],
            key=lambda c: c.time,
        )

    def funding(self, symbol: Symbol, start: datetime, end: datetime) -> list[FundingRate]:
        return sorted(
            [r for (s, t), r in self.saved_funding.items() if s is symbol and start <= t < end],
            key=lambda r: r.time,
        )


class MemoryProvider:
    def __init__(self, candles: Sequence[Candle], funding: Sequence[FundingRate] = ()) -> None:
        self.candles = list(candles)
        self.funding = list(funding)
        self.calls = 0

    def fetch_candles(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int
    ) -> list[Candle]:
        self.calls += 1
        return [c for c in self.candles if start <= c.time < end][:limit]

    def fetch_funding(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int
    ) -> list[FundingRate]:
        self.calls += 1
        return [r for r in self.funding if start <= r.time < end][:limit]
