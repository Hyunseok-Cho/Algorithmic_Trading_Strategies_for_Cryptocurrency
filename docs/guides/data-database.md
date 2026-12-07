# Data collection and PostgreSQL

The data layer supports Binance BTC/USDT spot and BTC/USDT:USDT linear perpetuals, hourly candles, and historical perpetual funding. It uses public CCXT requests without API keys or order execution. Importing modules or constructing a provider/engine does not open a network connection.

## Database configuration

Use a dedicated PostgreSQL database. Set `ASFC_DB_HOST`, `ASFC_DB_PORT`, `ASFC_DB_NAME`, `ASFC_DB_USER`, and `ASFC_DB_PASSWORD` as environment variables. `.env.example` documents the names; dotenv files are not automatically loaded. Passwords are kept as SecretStr and SQLAlchemy URL objects to handle reserved characters safely. SQL parameters are hidden in database errors.

From the repository root with the project installed and `ASFC_DB_*` exported as
process variables:

```powershell
python -m alembic upgrade head
```

For a local `.env`, use the explicit dotenv-aware Alembic example in
[research-workflow.md](research-workflow.md#apply-the-schema). The CLI and research
jobs load `.env` in a scoped context; `DatabaseSettings()` and Alembic do not.
The committed Docker template is `config/compose.postgres.yaml` and the example
host port is 5433. Run Docker Desktop before starting that service.

This creates `asfc_markets`, `asfc_candles`, `asfc_funding_rates`, and `asfc_alembic_version`. Tables use exact NUMERIC prices/rates and timezone-aware timestamps. Composite keys support symbol/time range queries and prevent duplicate records. Database constraints independently enforce supported markets, hourly candles, OHLC bounds, finite numbers, and perpetual funding.

<!-- Migration in progress: do not modify backend/ or backend_dev/ or their existing data. -->

ASFC uses separate table names and migration history. Existing datasets are neither copied nor changed automatically. To use the new repository, collect into the ASFC tables; any future transfer of saved data needs an explicit validated migration. Autogeneration is restricted to ASFC tables. Downgrades explicitly remove ASFC tables and their contents, so do not run downgrade against data you need to keep.

## Collect and store closed candles

```python
from datetime import UTC, datetime
from data import BinanceProvider, sync_candles
from database import DatabaseSettings, MarketDataRepository, build_engine, session_factory, transaction
from guardrails.enums import MarketType, Symbol

engine = build_engine(DatabaseSettings())
provider = BinanceProvider(MarketType.SPOT)
try:
    with transaction(session_factory(engine)) as session:
        processed = sync_candles(
            provider, MarketDataRepository(session), Symbol.BTC_SPOT,
            datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 2, 1, tzinfo=UTC),
            now=datetime.now(UTC),
        )
finally:
    provider.close()
    engine.dispose()
```

Ranges use inclusive start and exclusive end. Only completed candles are accepted, and range boundaries must align to UTC hours. Pagination uses bounded pages and explicitly advances the cursor. Duplicate, unordered, malformed, missing, or out-of-range records fail validation rather than being silently dropped or filled. All fetched records are validated before persistence. Network retries are bounded and apply only to transient network/rate-limit failures.

Repositories use PostgreSQL upserts: rerunning a range updates corrected values rather than adding duplicates. Returned counts represent processed input records, not distinct newly inserted rows. Repositories do not commit; `transaction` commits on success and rolls back on failure. Collection currently buffers the requested range in memory and restarts a failed range instead of persisting resume checkpoints. Split very large ranges into explicit chunks if needed.

## Funding and backtest data

`sync_funding` requires an explicit expected timestamp sequence. Funding schedules are event data, not an assumed eight-hour grid. Signed rates and missing historical mark prices are preserved; an absent rate is never replaced with zero implicitly.

`load_backtest_data(repository, config)` checks candle coverage including `warmup_bars`. For perpetual `strict` funding, an explicit schedule and provenance are required and compared with saved events. `assume_zero` explicitly returns no funding events. It does not assert that historical rates actually were zero. Spot does not query funding.

Candle `volume` preserves the CCXT-provided exchange value; no quote-volume conversion is performed. Metadata validation limits the provider to the requested spot or USDT linear swap market. Provider adapters reject binary floating-point OHLCV values and configure CCXT to retain decimal strings.

## Tests and CI

```powershell
python -m pytest tests/data tests/database -m "not integration"
# Set this only to a disposable database before running integration tests:
$env:ASFC_TEST_DATABASE_URL = "postgresql+psycopg://user:password@127.0.0.1:5432/asfc_test"
python -m pytest tests/database -m integration
```

PostgreSQL tests use a unique schema in an outer transaction that is rolled back, preserving pre-existing tables. They verify upgrade/downgrade, schema/model agreement, exact decimals, bounded reads, upserts, foreign keys, constraints, and commit/rollback. Without a test URL they skip locally and fail in CI.

The **Data and PostgreSQL** job uses a disposable PostgreSQL 16 service and deterministic fake exchange pages. CI does not require public exchange connectivity or real credentials. Add this job to required merge checks after its first successful run. Data collection remains a Python/research-job API; the user CLI runs a YAML backtest. The full research jobs provide snapshot audits and provenance-aware execution resume; see [research-workflow.md](research-workflow.md).
