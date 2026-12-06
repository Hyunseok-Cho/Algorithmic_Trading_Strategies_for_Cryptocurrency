"""Public Binance spot/perpetual data; network access occurs only in fetch methods."""

import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import ccxt
from pydantic import ValidationError

from data.validation import time_range
from guardrails.enums import MarketType, Symbol
from guardrails.errors import DataValidationError, ProviderError
from guardrails.models import Candle, FundingRate

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MILLISECOND = timedelta(milliseconds=1)


class MarketDataProvider(Protocol):
    def fetch_candles(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int
    ) -> Sequence[Candle]: ...
    def fetch_funding(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int
    ) -> Sequence[FundingRate]: ...


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("Expected an exact exchange number, not a binary float")
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError("Exchange number must be finite")
    return result


def _timestamp(value: Any) -> datetime:
    if type(value) is not int:
        raise ValueError("Expected integer millisecond timestamp")
    return EPOCH + value * MILLISECOND


class BinanceProvider:
    def __init__(
        self,
        market_type: MarketType,
        *,
        client: Any = None,
        max_retries: int = 3,
        timeout_ms: int = 30000,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not isinstance(market_type, MarketType):
            raise ValueError("Expected MarketType")
        if type(max_retries) is not int or not 0 <= max_retries <= 10:
            raise ValueError("max_retries must be an integer in [0, 10]")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("timeout_ms must be positive")
        self.market_type = market_type
        constructor = ccxt.binance if market_type is MarketType.SPOT else ccxt.binanceusdm
        self._client = constructor() if client is None else client
        expected_id = "binance" if market_type is MarketType.SPOT else "binanceusdm"
        if self._client.id != expected_id:
            raise ValueError("Client does not match the selected market")
        self._client.enableRateLimit = True
        self._client.number = str
        self._client.timeout = timeout_ms
        self._client.options.update(
            {
                "defaultType": "spot" if market_type is MarketType.SPOT else "swap",
                "fetchCurrencies": False,
                "maxRetriesOnFailure": 0,
            }
        )
        self._sleep = sleep
        self._retries = max_retries
        self._markets: Mapping[str, Any] | None = None
        self._closed = False

    def _request[T](self, operation: Callable[[], T]) -> T:
        if self._closed:
            raise ProviderError("Provider is closed")
        for attempt in range(self._retries + 1):
            try:
                return operation()
            except (ccxt.NetworkError, ccxt.RateLimitExceeded) as error:
                if attempt == self._retries:
                    raise ProviderError("Exchange request exhausted bounded retries") from error
                self._sleep(min(2.0**attempt, 30.0))
            except ccxt.BaseError as error:
                raise ProviderError("Exchange request failed") from error
        raise ProviderError("Unreachable retry state")

    def _validate_symbol(self, symbol: Symbol) -> None:
        if not isinstance(symbol, Symbol) or symbol.market_type is not self.market_type:
            raise DataValidationError("Symbol does not match provider market")
        if self._markets is None:
            result = self._request(self._client.load_markets)
            if not isinstance(result, Mapping):
                raise DataValidationError("Invalid market metadata")
            self._markets = result
        market = self._markets.get(symbol.value)
        if not isinstance(market, Mapping):
            raise DataValidationError("Symbol is absent from exchange metadata")
        if self.market_type is MarketType.SPOT:
            supported = market.get("spot") is True and market.get("contract") is not True
        else:
            supported = (
                market.get("swap") is True
                and market.get("linear") is True
                and market.get("settle") == "USDT"
            )
        if not supported:
            raise DataValidationError("Exchange market metadata is incompatible")

    def _page(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int, *, funding: bool
    ) -> Any:
        start, end = time_range(start, end, hourly=not funding)
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Page limit must be an integer in [1, 1000]")
        self._validate_symbol(symbol)
        since = (start - EPOCH) // MILLISECOND
        until = (end - EPOCH) // MILLISECOND - 1
        if funding:
            if symbol.market_type is not MarketType.PERPETUAL:
                raise DataValidationError("Spot markets do not have perpetual funding")
            return self._request(
                lambda: self._client.fetch_funding_rate_history(
                    symbol.value,
                    since=since,
                    limit=limit,
                    params={"until": until, "paginate": False},
                )
            )
        return self._request(
            lambda: self._client.fetch_ohlcv(
                symbol.value,
                timeframe="1h",
                since=since,
                limit=limit,
                params={"until": until, "paginate": False},
            )
        )

    def fetch_candles(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int = 500
    ) -> list[Candle]:
        page = self._page(symbol, start, end, limit, funding=False)
        if not isinstance(page, list) or len(page) > limit:
            raise DataValidationError("Exchange returned an invalid candle page")
        result: list[Candle] = []
        try:
            for row in page:
                if not isinstance(row, (tuple, list)) or len(row) != 6:
                    raise ValueError("Expected six OHLCV fields")
                result.append(
                    Candle(
                        time=_timestamp(row[0]),
                        open=_decimal(row[1]),
                        high=_decimal(row[2]),
                        low=_decimal(row[3]),
                        close=_decimal(row[4]),
                        volume=_decimal(row[5]),
                    )
                )
        except (ValueError, TypeError, InvalidOperation, OverflowError, ValidationError) as error:
            raise DataValidationError("Invalid exchange candle data") from error
        # Do not silently drop malformed, duplicate, or out-of-range exchange records.
        from data.validation import validate_candles

        validate_candles(result, start, end, complete=False)
        return result

    def fetch_funding(
        self, symbol: Symbol, start: datetime, end: datetime, limit: int = 500
    ) -> list[FundingRate]:
        page = self._page(symbol, start, end, limit, funding=True)
        if not isinstance(page, list) or len(page) > limit:
            raise DataValidationError("Exchange returned an invalid funding page")
        result: list[FundingRate] = []
        try:
            for row in page:
                if not isinstance(row, Mapping) or row.get("symbol") != symbol.value:
                    raise ValueError("Unexpected funding symbol")
                info = row.get("info") or {}
                mark = info.get("markPrice")
                result.append(
                    FundingRate(
                        time=_timestamp(row["timestamp"]),
                        rate=_decimal(row["fundingRate"]),
                        mark_price=None if mark in (None, "") else _decimal(mark),
                        source="binance:ccxt:fundingRateHistory",
                    )
                )
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            InvalidOperation,
            OverflowError,
            ValidationError,
        ) as error:
            raise DataValidationError("Invalid exchange funding data") from error
        from data.validation import validate_funding

        validate_funding(result, start, end)
        return result

    def close(self) -> None:
        if not self._closed:
            self._client.close()
            self._closed = True
