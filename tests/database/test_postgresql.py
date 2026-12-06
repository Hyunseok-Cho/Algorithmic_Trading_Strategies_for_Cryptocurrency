"""Real PostgreSQL checks. Every test uses a new schema inside a rolled-back transaction."""

import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from data.validation import HOUR
from database.connection import transaction
from database.models import Base, CandleRow, FundingRow
from database.repository import MarketDataRepository
from guardrails.enums import Symbol
from tests.fixtures.market_data import START, candle, rate

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def connection() -> Iterator[Connection]:
    url = os.environ.get("ASFC_TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("ASFC_TEST_DATABASE_URL is required for PostgreSQL CI checks")
        pytest.skip("Set ASFC_TEST_DATABASE_URL to a disposable PostgreSQL database")
    engine = create_engine(url, hide_parameters=True, connect_args={"options": "-c timezone=UTC"})
    if engine.dialect.name != "postgresql":
        raise ValueError("PostgreSQL integration tests require PostgreSQL")
    try:
        with engine.connect() as conn:
            outer = conn.begin()
            try:
                schema = "asfc_test_" + uuid4().hex
                conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                conn.execute(text(f'SET LOCAL search_path TO "{schema}"'))
                conn.execute(text("CREATE TABLE legacy_sentinel (id integer primary key)"))
                conn.execute(text("INSERT INTO legacy_sentinel VALUES (1)"))
                config = Config(str(ROOT / "alembic.ini"))
                config.attributes["connection"] = conn
                command.upgrade(config, "head")
                yield conn
            finally:
                outer.rollback()
    finally:
        engine.dispose()


def test_upgrade_idempotence_schema_and_downgrade_preserve_other_tables(
    connection: Connection,
) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {
        "asfc_alembic_version",
        "legacy_sentinel",
    }
    context = MigrationContext.configure(
        connection,
        opts={
            "version_table": "asfc_alembic_version",
            "include_object": lambda obj, name, kind, reflected, compare_to: (
                name != "legacy_sentinel"
            ),
        },
    )
    assert compare_metadata(context, Base.metadata) == []
    command.check(config)
    command.downgrade(config, "base")
    assert set(inspect(connection).get_table_names()) == {"asfc_alembic_version", "legacy_sentinel"}
    assert connection.scalar(text("SELECT id FROM legacy_sentinel")) == 1
    command.upgrade(config, "head")


def test_exact_upserts_market_separation_and_exclusive_range(connection: Connection) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        repo = MarketDataRepository(session)
        assert repo.store_candles(Symbol.BTC_SPOT, [candle(0), candle(1)]) == 2
        assert repo.candles(Symbol.BTC_SPOT, START, START + HOUR)[0].close == 100
        repo.store_candles(Symbol.BTC_SPOT, [candle(0, "102"), candle(1)])
        repo.store_candles(Symbol.BTC_PERPETUAL, [candle(0)])
        stored = repo.candles(Symbol.BTC_SPOT, START, START + HOUR)
        assert len(stored) == 1 and stored[0].close == 102
        assert stored[0].volume == Decimal("1.234567890123456789")
        assert stored[0].time == START
        assert session.scalar(select(func.count()).select_from(CandleRow)) == 3
        repo.store_funding(Symbol.BTC_PERPETUAL, [rate(0)])
        repo.store_funding(Symbol.BTC_PERPETUAL, [rate(0, "-0.0002")])
        assert repo.funding(Symbol.BTC_PERPETUAL, START, START + HOUR)[0].rate == Decimal("-0.0002")
        assert session.scalar(select(func.count()).select_from(FundingRow)) == 1


def test_transaction_commit_and_rollback(connection: Connection) -> None:
    factory = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
    with pytest.raises(RuntimeError, match="abort"):
        with transaction(factory) as session:
            MarketDataRepository(session).store_candles(Symbol.BTC_SPOT, [candle(0)])
            raise RuntimeError("abort")
    assert connection.scalar(select(func.count()).select_from(CandleRow)) == 0
    with transaction(factory) as session:
        MarketDataRepository(session).store_candles(Symbol.BTC_SPOT, [candle(0)])
    assert connection.scalar(select(func.count()).select_from(CandleRow)) == 1


@pytest.mark.parametrize(
    "column,value",
    [("open", "0"), ("high", "99"), ("volume", "-1"), ("close", "NaN"), ("high", "Infinity")],
)
def test_database_rejects_invalid_prices_even_without_models(
    connection: Connection,
    column: str,
    value: str,
) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        repo = MarketDataRepository(session)
        repo.store_candles(Symbol.BTC_SPOT, [candle(0)])
        with pytest.raises(IntegrityError), session.begin_nested():
            session.execute(
                text(f'UPDATE asfc_candles SET "{column}" = :value'), {"value": Decimal(value)}
            )


def test_database_enforces_foreign_keys_and_hourly_alignment(connection: Connection) -> None:
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(
            text("INSERT INTO asfc_candles VALUES ('ETH/USDT', :time, 100,110,90,100,1)"),
            {"time": START},
        )
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        MarketDataRepository(session).store_candles(Symbol.BTC_SPOT, [candle(0)])
        with pytest.raises(IntegrityError), session.begin_nested():
            session.execute(text("UPDATE asfc_candles SET time = time + interval '1 minute'"))


def test_repository_batches_more_than_500_rows(connection: Connection) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        repo = MarketDataRepository(session)
        rows = [candle(hour) for hour in range(501)]
        assert repo.store_candles(Symbol.BTC_SPOT, rows) == 501
        assert repo.store_candles(Symbol.BTC_SPOT, rows) == 501
        assert len(repo.candles(Symbol.BTC_SPOT, START, START + 501 * HOUR)) == 501


def test_full_paginated_sync_uses_postgres_repository(connection: Connection) -> None:
    from data.service import sync_candles
    from tests.fixtures.market_data import MemoryProvider

    with Session(connection, join_transaction_mode="create_savepoint") as session:
        repo = MarketDataRepository(session)
        assert (
            sync_candles(
                MemoryProvider([candle(h) for h in range(3)]),
                repo,
                Symbol.BTC_SPOT,
                START,
                START + 3 * HOUR,
                now=START + 4 * HOUR,
                page_size=1,
            )
            == 3
        )
        assert len(repo.candles(Symbol.BTC_SPOT, START, START + 3 * HOUR)) == 3


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO asfc_markets VALUES ('ETH/USDT','spot')",
        "INSERT INTO asfc_markets VALUES ('BTC/USDT','perpetual')",
        "INSERT INTO asfc_funding_rates VALUES ('BTC/USDT', '2024-01-01', 0, NULL, 'test')",
        "INSERT INTO asfc_funding_rates VALUES ('BTC/USDT:USDT', '2024-01-01', 0, -1, 'test')",
        "INSERT INTO asfc_funding_rates VALUES ('BTC/USDT:USDT', '2024-01-01', 0, NULL, ' ')",
    ],
)
def test_database_market_and_funding_constraints(connection: Connection, statement: str) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        repo = MarketDataRepository(session)
        repo.store_candles(Symbol.BTC_SPOT, [candle(0)])
        repo.store_candles(Symbol.BTC_PERPETUAL, [candle(0)])
        with pytest.raises(IntegrityError), session.begin_nested():
            session.execute(text(statement))
