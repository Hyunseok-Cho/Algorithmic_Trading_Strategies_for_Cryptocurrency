"""Collect complete closed-bar ranges before writing in a caller-owned transaction."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from data.provider import MILLISECOND, MarketDataProvider
from data.validation import HOUR, time_range, utc, validate_candles, validate_funding
from guardrails.enums import FundingMode, MarketType, Symbol
from guardrails.errors import DataValidationError
from guardrails.models import BacktestConfig, Candle, FundingRate


class DataRepository(Protocol):
    def store_candles(self, symbol: Symbol, candles: Sequence[Candle]) -> int: ...
    def store_funding(self, symbol: Symbol, rates: Sequence[FundingRate]) -> int: ...
    def candles(self, symbol: Symbol, start: datetime, end: datetime) -> list[Candle]: ...
    def funding(self, symbol: Symbol, start: datetime, end: datetime) -> list[FundingRate]: ...


def sync_candles(
    provider: MarketDataProvider,
    repository: DataRepository,
    symbol: Symbol,
    start: datetime,
    end: datetime,
    *,
    now: datetime,
    page_size: int = 500,
) -> int:
    if type(page_size) is not int or not 1 <= page_size <= 1000:
        raise ValueError("page_size must be an integer in [1, 1000]")
    start, end = time_range(start, end)
    cutoff = utc(now).replace(minute=0, second=0, microsecond=0)
    if end > cutoff:
        raise DataValidationError("Requested range includes unfinished or future candles")
    collected: list[Candle] = []
    cursor = start
    while cursor < end:
        page = list(provider.fetch_candles(symbol, cursor, end, page_size))
        validate_candles(page, cursor, end, complete=False)
        if not page:
            break
        collected.extend(page)
        cursor = page[-1].time + HOUR
    validate_candles(collected, start, end)
    return repository.store_candles(symbol, collected)


def sync_funding(
    provider: MarketDataProvider,
    repository: DataRepository,
    symbol: Symbol,
    start: datetime,
    end: datetime,
    *,
    expected_times: Sequence[datetime],
    page_size: int = 500,
) -> int:
    if type(page_size) is not int or not 1 <= page_size <= 1000:
        raise ValueError("page_size must be an integer in [1, 1000]")
    start, end = time_range(start, end, hourly=False)
    if symbol.market_type is not MarketType.PERPETUAL:
        raise DataValidationError("Funding is only supported for perpetual markets")
    collected: list[FundingRate] = []
    cursor = start
    while cursor < end:
        page = list(provider.fetch_funding(symbol, cursor, end, page_size))
        validate_funding(page, cursor, end)
        if not page:
            break
        collected.extend(page)
        cursor = page[-1].time + MILLISECOND
    validate_funding(collected, start, end, expected_times=expected_times)
    return repository.store_funding(symbol, collected)


def load_backtest_data(
    repository: DataRepository,
    config: BacktestConfig,
) -> tuple[list[Candle], list[FundingRate]]:
    start = config.start_time - config.warmup_bars * HOUR
    candles = repository.candles(config.symbol, start, config.end_time)
    validate_candles(candles, start, config.end_time)
    funding: list[FundingRate] = []
    if config.market_type is MarketType.PERPETUAL and config.funding_mode is FundingMode.STRICT:
        if config.expected_funding_times is None or config.funding_schedule_source is None:
            raise DataValidationError("Strict funding requires an explicit schedule and source")
        funding = repository.funding(config.symbol, config.start_time, config.end_time)
        validate_funding(
            funding,
            config.start_time,
            config.end_time,
            expected_times=config.expected_funding_times,
        )
    return candles, funding
