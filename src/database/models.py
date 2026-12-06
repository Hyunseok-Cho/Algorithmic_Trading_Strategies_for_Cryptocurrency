"""Independent ASFC market-data tables; migrations never alter the previous project tables."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, MetaData, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


class MarketRow(Base):
    __tablename__ = "asfc_markets"
    __table_args__ = (
        CheckConstraint(
            "(symbol = 'BTC/USDT' AND market_type = 'spot') OR "
            "(symbol = 'BTC/USDT:USDT' AND market_type = 'perpetual')",
            name="supported_market",
        ),
    )
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    market_type: Mapped[str] = mapped_column(String(16))


class CandleRow(Base):
    __tablename__ = "asfc_candles"
    __table_args__ = (
        CheckConstraint(
            "open > 0 AND high > 0 AND low > 0 AND close > 0 AND volume >= 0 "
            "AND low <= open AND low <= close AND high >= open AND high >= close",
            name="ohlcv",
        ),
        CheckConstraint(
            " AND ".join(
                f"{c} > '-Infinity'::numeric AND {c} < 'Infinity'::numeric"
                for c in ("open", "high", "low", "close", "volume")
            ),
            name="finite",
        ),
        CheckConstraint(
            "date_trunc('hour', time AT TIME ZONE 'UTC') = time AT TIME ZONE 'UTC'", name="hourly"
        ),
    )
    symbol: Mapped[str] = mapped_column(ForeignKey("asfc_markets.symbol"), primary_key=True)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    open: Mapped[Decimal] = mapped_column(Numeric())
    high: Mapped[Decimal] = mapped_column(Numeric())
    low: Mapped[Decimal] = mapped_column(Numeric())
    close: Mapped[Decimal] = mapped_column(Numeric())
    volume: Mapped[Decimal] = mapped_column(Numeric())


class FundingRow(Base):
    __tablename__ = "asfc_funding_rates"
    __table_args__ = (
        CheckConstraint("symbol = 'BTC/USDT:USDT'", name="perpetual"),
        CheckConstraint(
            "rate > '-Infinity'::numeric AND rate < 'Infinity'::numeric "
            "AND (mark_price IS NULL OR (mark_price > 0 AND mark_price < 'Infinity'::numeric))",
            name="finite",
        ),
        CheckConstraint("length(trim(source)) > 0", name="source"),
    )
    symbol: Mapped[str] = mapped_column(ForeignKey("asfc_markets.symbol"), primary_key=True)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    rate: Mapped[Decimal] = mapped_column(Numeric())
    mark_price: Mapped[Decimal | None] = mapped_column(Numeric())
    source: Mapped[str] = mapped_column(String(256))
