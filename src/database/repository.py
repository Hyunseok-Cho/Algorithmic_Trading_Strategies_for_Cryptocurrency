"""Idempotent PostgreSQL persistence in a caller-owned transaction."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data.validation import HOUR, time_range, validate_candles, validate_funding
from database.models import CandleRow, FundingRow, MarketRow
from guardrails.enums import MarketType, Symbol
from guardrails.errors import DataValidationError
from guardrails.models import Candle, FundingRate


class MarketDataRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _market(self, symbol: Symbol) -> None:
        if not isinstance(symbol, Symbol):
            raise DataValidationError("Expected a supported Symbol enum")
        self.session.execute(
            insert(MarketRow)
            .values(symbol=symbol.value, market_type=symbol.market_type.value)
            .on_conflict_do_nothing(index_elements=["symbol"])
        )

    def store_candles(self, symbol: Symbol, candles: Sequence[Candle]) -> int:
        if not candles:
            return 0
        validate_candles(candles, candles[0].time, candles[-1].time + HOUR, complete=False)
        self._market(symbol)
        for offset in range(0, len(candles), 500):
            values = [
                c.model_dump() | {"symbol": symbol.value} for c in candles[offset : offset + 500]
            ]
            statement = insert(CandleRow).values(values)
            self.session.execute(
                statement.on_conflict_do_update(
                    index_elements=["symbol", "time"],
                    set_={
                        name: statement.excluded[name]
                        for name in ("open", "high", "low", "close", "volume")
                    },
                )
            )
        return len(candles)

    def store_funding(self, symbol: Symbol, rates: Sequence[FundingRate]) -> int:
        if symbol.market_type is not MarketType.PERPETUAL:
            raise DataValidationError("Cannot store funding for spot")
        if not rates:
            return 0
        from datetime import timedelta

        validate_funding(rates, rates[0].time, rates[-1].time + timedelta(microseconds=1))
        self._market(symbol)
        for offset in range(0, len(rates), 500):
            statement = insert(FundingRow).values(
                [r.model_dump() | {"symbol": symbol.value} for r in rates[offset : offset + 500]]
            )
            self.session.execute(
                statement.on_conflict_do_update(
                    index_elements=["symbol", "time"],
                    set_={
                        name: statement.excluded[name] for name in ("rate", "mark_price", "source")
                    },
                )
            )
        return len(rates)

    def candles(self, symbol: Symbol, start: datetime, end: datetime) -> list[Candle]:
        start, end = time_range(start, end)
        rows = self.session.scalars(
            select(CandleRow)
            .where(CandleRow.symbol == symbol.value, CandleRow.time >= start, CandleRow.time < end)
            .order_by(CandleRow.time)
            .execution_options(populate_existing=True)
        ).all()
        return [Candle.model_validate(row, from_attributes=True) for row in rows]

    def funding(self, symbol: Symbol, start: datetime, end: datetime) -> list[FundingRate]:
        start, end = time_range(start, end, hourly=False)
        if symbol.market_type is not MarketType.PERPETUAL:
            raise DataValidationError("Cannot query funding for spot")
        rows = self.session.scalars(
            select(FundingRow)
            .where(
                FundingRow.symbol == symbol.value, FundingRow.time >= start, FundingRow.time < end
            )
            .order_by(FundingRow.time)
            .execution_options(populate_existing=True)
        ).all()
        return [FundingRate.model_validate(row, from_attributes=True) for row in rows]
