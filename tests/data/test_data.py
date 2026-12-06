from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import ccxt
import pytest
from pydantic import ValidationError

from data.provider import BinanceProvider
from data.service import load_backtest_data, sync_candles, sync_funding
from data.validation import HOUR, time_range, validate_candles, validate_funding
from guardrails.enums import MarketType, Symbol
from guardrails.errors import DataValidationError, ProviderError
from guardrails.models import BacktestConfig, FundingRate
from tests.fixtures.market_data import START, MemoryProvider, MemoryRepository, candle, rate


@pytest.mark.parametrize("hours", [[0, 1, 2], []])
def test_coverage_counts(hours: list[int]) -> None:
    if hours:
        validate_candles([candle(h) for h in hours], START, START + 3 * HOUR)
    else:
        with pytest.raises(DataValidationError):
            validate_candles([], START, START + HOUR)


@pytest.mark.parametrize(
    "hours", [[1, 2], [0, 1], [0, 2], [0, 0, 1], [1, 0, 2], [-1, 0, 1], [0, 1, 3]]
)
def test_missing_duplicate_unordered_and_out_of_range_bars(hours: list[int]) -> None:
    with pytest.raises(DataValidationError):
        validate_candles([candle(h) for h in hours], START, START + 3 * HOUR)


def test_naive_unaligned_and_reverse_ranges() -> None:
    for start, end in [
        (datetime(2024, 1, 1), START + HOUR),
        (START, START),
        (START + timedelta(minutes=1), START + HOUR),
    ]:
        with pytest.raises(DataValidationError):
            time_range(start, end)


def test_paginated_sync_is_complete_and_idempotent() -> None:
    provider = MemoryProvider([candle(h) for h in range(5)])
    repo = MemoryRepository()
    for _ in range(2):
        assert (
            sync_candles(
                provider,
                repo,
                Symbol.BTC_SPOT,
                START,
                START + 5 * HOUR,
                now=START + 6 * HOUR,
                page_size=2,
            )
            == 5
        )
    assert len(repo.saved_candles) == 5
    assert provider.calls == 6


def test_missing_page_does_not_write_partial_data() -> None:
    repo = MemoryRepository()
    with pytest.raises(DataValidationError):
        sync_candles(
            MemoryProvider([candle(0), candle(2)]),
            repo,
            Symbol.BTC_SPOT,
            START,
            START + 3 * HOUR,
            now=START + 4 * HOUR,
            page_size=1,
        )
    assert not repo.saved_candles


def test_unfinished_candle_is_rejected_before_fetch() -> None:
    provider = MemoryProvider([candle(0)])
    with pytest.raises(DataValidationError, match="unfinished"):
        sync_candles(
            provider,
            MemoryRepository(),
            Symbol.BTC_SPOT,
            START,
            START + HOUR,
            now=START + timedelta(minutes=59),
        )
    assert provider.calls == 0


def test_funding_schedule_is_explicit_not_assumed() -> None:
    rates = [rate(0), rate(3, "0.0002"), rate(11)]
    repo = MemoryRepository()
    count = sync_funding(
        MemoryProvider([], rates),
        repo,
        Symbol.BTC_PERPETUAL,
        START,
        START + 12 * HOUR,
        expected_times=[r.time for r in rates],
        page_size=1,
    )
    assert count == 3
    assert repo.funding(Symbol.BTC_PERPETUAL, START, START + HOUR)[0].rate < 0
    with pytest.raises(DataValidationError):
        validate_funding(rates, START, START + 12 * HOUR, expected_times=[START])
    with pytest.raises(DataValidationError):
        sync_funding(
            MemoryProvider([]), repo, Symbol.BTC_SPOT, START, START + HOUR, expected_times=[]
        )


def test_backtest_loading_requires_warmup_and_strict_funding() -> None:
    repo = MemoryRepository()
    repo.store_candles(Symbol.BTC_PERPETUAL, [candle(h) for h in range(3)])
    payload = dict(
        market_type="perpetual",
        symbol="BTC/USDT:USDT",
        strategy_id="rsi",
        start_time=START + HOUR,
        end_time=START + 3 * HOUR,
        warmup_bars=1,
        initial_capital="1000",
        fee_rate_open="0",
        fee_rate_close="0",
        slippage_bps="0",
    )
    with pytest.raises(DataValidationError, match="explicit schedule"):
        load_backtest_data(repo, BacktestConfig.model_validate(payload))
    config = BacktestConfig.model_validate(
        payload | {"expected_funding_times": [START + HOUR], "funding_schedule_source": "fixture"}
    )
    with pytest.raises(DataValidationError, match="schedule"):
        load_backtest_data(repo, config)
    repo.store_funding(Symbol.BTC_PERPETUAL, [rate(1)])
    candles, funding = load_backtest_data(repo, config)
    assert len(candles) == 3 and len(funding) == 1
    zero = BacktestConfig.model_validate(payload | {"funding_mode": "assume_zero"})
    assert load_backtest_data(repo, zero)[1] == []
    del repo.saved_candles[(Symbol.BTC_PERPETUAL, START)]
    with pytest.raises(DataValidationError, match="coverage"):
        load_backtest_data(repo, zero)


@pytest.mark.parametrize("changes", [{"rate": "NaN"}, {"mark_price": "0"}, {"source": " "}])
def test_funding_record_validation(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        FundingRate.model_validate(rate(0).model_dump() | changes)


class FakeExchange:
    def __init__(self, perpetual: bool = False) -> None:
        self.id = "binanceusdm" if perpetual else "binance"
        self.options: dict[str, Any] = {}
        self.enableRateLimit = False
        self.number: Any = None
        self.timeout = 0
        self.perpetual = perpetual
        self.loads = 0
        self.calls: list[dict[str, Any]] = []
        self.rows: Any = [
            [int(START.timestamp() * 1000), "100", "110", "90", "101", "0.1234567890123456789"]
        ]
        self.errors: list[Exception] = []
        self.closed = False

    def load_markets(self) -> dict[str, Any]:
        self.loads += 1
        if self.perpetual:
            return {"BTC/USDT:USDT": {"swap": True, "linear": True, "settle": "USDT"}}
        return {"BTC/USDT": {"spot": True, "contract": False}}

    def fetch_ohlcv(self, symbol: str, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.errors:
            raise self.errors.pop(0)
        return self.rows

    def fetch_funding_rate_history(self, symbol: str, **kwargs: Any) -> Any:
        return self.fetch_ohlcv(symbol, **kwargs)

    def close(self) -> None:
        self.closed = True


def test_provider_exact_decimals_lazy_metadata_and_exclusive_bounds() -> None:
    client = FakeExchange()
    provider = BinanceProvider(MarketType.SPOT, client=client)
    assert client.loads == 0 and client.number is str
    rows = provider.fetch_candles(Symbol.BTC_SPOT, START, START + HOUR)
    assert rows[0].volume == Decimal("0.1234567890123456789")
    assert client.calls[0]["params"]["until"] == int((START + HOUR).timestamp() * 1000) - 1
    provider.fetch_candles(Symbol.BTC_SPOT, START, START + HOUR)
    assert client.loads == 1
    provider.close()
    assert client.closed
    with pytest.raises(ProviderError, match="closed"):
        provider.fetch_candles(Symbol.BTC_SPOT, START, START + HOUR)


@pytest.mark.parametrize(
    "rows", [None, [[0]], [[int(START.timestamp() * 1000), 100.0, "110", "90", "100", "1"]]]
)
def test_provider_rejects_malformed_and_lossy_exchange_values(rows: Any) -> None:
    client = FakeExchange()
    client.rows = rows
    with pytest.raises(DataValidationError):
        BinanceProvider(MarketType.SPOT, client=client).fetch_candles(
            Symbol.BTC_SPOT, START, START + HOUR
        )


def test_provider_retry_budget() -> None:
    client = FakeExchange()
    client.errors = [ccxt.NetworkError("offline"), ccxt.NetworkError("offline")]
    delays: list[float] = []
    provider = BinanceProvider(MarketType.SPOT, client=client, max_retries=1, sleep=delays.append)
    with pytest.raises(ProviderError, match="retries"):
        provider.fetch_candles(Symbol.BTC_SPOT, START, START + HOUR)
    assert delays == [1.0] and len(client.calls) == 2


def test_provider_funding_normalization_and_market_guard() -> None:
    client = FakeExchange(perpetual=True)
    client.rows = [
        {
            "symbol": "BTC/USDT:USDT",
            "timestamp": int(START.timestamp() * 1000),
            "fundingRate": "-0.0001",
            "info": {"markPrice": ""},
        }
    ]
    provider = BinanceProvider(MarketType.PERPETUAL, client=client)
    assert provider.fetch_funding(Symbol.BTC_PERPETUAL, START, START + HOUR)[0].mark_price is None
    with pytest.raises(DataValidationError):
        provider.fetch_candles(Symbol.BTC_SPOT, START, START + HOUR)


@pytest.mark.parametrize("value", [0, -1, 1001, True])
def test_invalid_pagination_limits(value: int) -> None:
    with pytest.raises(ValueError):
        sync_candles(
            MemoryProvider([]),
            MemoryRepository(),
            Symbol.BTC_SPOT,
            START,
            START + HOUR,
            now=START + HOUR,
            page_size=value,
        )


def test_provider_rejects_duplicate_out_of_range_and_unaligned_pages() -> None:
    client = FakeExchange()
    row = client.rows[0]
    for rows in (
        [row, row],
        [[int((START + HOUR).timestamp() * 1000), *row[1:]]],
        [[int(START.timestamp() * 1000) + 60000, *row[1:]]],
    ):
        client.rows = rows
        with pytest.raises(DataValidationError):
            BinanceProvider(MarketType.SPOT, client=client).fetch_candles(
                Symbol.BTC_SPOT, START, START + HOUR
            )


def test_permanent_exchange_error_does_not_retry() -> None:
    client = FakeExchange()
    client.errors = [ccxt.BadSymbol("bad symbol")]
    delays: list[float] = []
    with pytest.raises(ProviderError, match="failed"):
        BinanceProvider(MarketType.SPOT, client=client, sleep=delays.append).fetch_candles(
            Symbol.BTC_SPOT, START, START + HOUR
        )
    assert delays == [] and len(client.calls) == 1


def test_transient_exchange_error_can_recover() -> None:
    client = FakeExchange()
    client.errors = [ccxt.NetworkError("temporary")]
    delays: list[float] = []
    result = BinanceProvider(MarketType.SPOT, client=client, sleep=delays.append).fetch_candles(
        Symbol.BTC_SPOT, START, START + HOUR
    )
    assert len(result) == 1 and delays == [1.0]
