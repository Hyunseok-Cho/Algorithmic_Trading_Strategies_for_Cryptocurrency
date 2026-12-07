# Algorithmic Trading Strategies for Cryptocurrency

Final project by Hyunseok Cho, supervised by Anna Gorawska.

ASFC is a Python backtesting research project for Binance BTC hourly spot and
USDT perpetual data. The root project implements RSI, MACD, RSI+MACD and Bollinger
mean reversion (18 strategy versions), PostgreSQL market-data storage, a common
backtest engine and per-configuration report bundles.

## Install

Use Python 3.12 or later. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `.env` and replace the example password. On Linux/macOS, activate with
`source .venv/bin/activate`. Existing installations should keep their own `.env`.

## Prepare PostgreSQL and data

Start Docker Desktop (or your Docker daemon) before running Compose:

```powershell
docker compose --env-file .env -f config/compose.postgres.yaml up -d --wait db
```

Apply the ASFC migrations using the `.env`-aware Python example in the
[research workflow](docs/guides/research-workflow.md#apply-the-schema).
Then download the research data explicitly for a fresh database:

```powershell
python -m report_jobs.prepare_funding
python -m report_jobs.prepare_btc_data --sync --output outputs/data-audit/data_snapshot.json
```

These commands use public Binance data; no exchange API key is required. Existing
data can be checked without downloading by omitting `--sync`.

## Run a backtest

```powershell
python -m cli --config backtest_configs/rsi/v1/spot_long_1x.yaml --check
python -m cli --config backtest_configs/rsi/v1/spot_long_1x.yaml
```

`python run_backtest.py --config <YAML>` and `asfc --config <YAML>` are equivalent
entry points. `--check` validates configuration without connecting to the DB.
Execution reads stored candles/funding and writes a separate ten-file report
bundle under `outputs/<strategy>/<version>/<YAML stem>/`.

## Research protocol

The current inventory contains 1,000 configurations for 2024-01-01 through
2026-10-31 UTC, with 100 warmup hours and 1,000 USDT initial equity. The declared
taker scenario applies spot fees of 0.1% and perpetual fees of 0.05% per fill,
5 bps modeled slippage per fill and historical perpetual funding.

Bollinger V1 explicitly compares dynamic and fixed middle-band exits at the same
allocation. RSI+MACD V4-V6 use long SL4/TP12 and short SL2/TP4; V4 locks both
directions after protective exits, while V5/V6 lock shorts only. V6 uses matched
notional sizing. These are simulation assumptions, not live-trading guarantees.

## Documentation

- [Documentation index](docs/README.md)
- [Final strategy comparison](docs/research/strategy-comparison.md)
- [Final validation record](docs/research/final-validation.md)
- [Research workflow and reproducibility](docs/guides/research-workflow.md)
- [CLI](docs/guides/cli.md), [configuration](docs/guides/configuration.md),
  [data and database](docs/guides/data-database.md)
- [Indicators](docs/guides/indicators.md), [strategies](docs/guides/strategies.md),
  [engine](docs/guides/engine-rsi-v1.md), [risk metrics](docs/guides/risk-metrics.md)
- [Report files](docs/guides/reporting.md), [development and CI](docs/guides/development.md)
- [Validation protocol and simulation limits](docs/migrations/validation-protocol.md)
- [Configuration scope and provenance](docs/migrations/runtime-scope-audit.md)

## Local checks

```powershell
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest -m "not integration and not network"
python -m build
python tests/packaging/check_install.py
```

PostgreSQL integration tests require a dedicated test database; see
[development.md](docs/guides/development.md). Generated outputs and real `.env`
files are ignored. The retired source trees have been removed. Historical numerical
parity evidence remains archived; current research jobs run independently and audit
report integrity. See the [removal record](docs/migrations/legacy-removal.md) for
validation modes and the pre-removal recovery revision.
