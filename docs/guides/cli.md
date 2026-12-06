# Backtest CLI

After `python -m pip install -e ".[dev]"`, choose one equivalent entry point:

```powershell
python run_backtest.py --config backtest_configs/rsi/v3/perpetual_long_short_2x_sl4_tp8.yaml
python -m cli --config backtest_configs/rsi/v3/perpetual_long_short_2x_sl4_tp8.yaml
asfc --config backtest_configs/rsi/v3/perpetual_long_short_2x_sl4_tp8.yaml
```

The repository script requires a checkout. `python -m cli` and the installed `asfc`
command also work outside the repository. Common defaults are bundled in the wheel,
using `config/defaults.yaml` as their single build source. Editable checkouts read that
source file. Pass `--defaults path/to/defaults.yaml` to explicitly override it.
All relative config, dotenv, defaults and output paths resolve from the working directory.

## Database and environment

Create a local `.env` using `.env.example` and set your PostgreSQL connection values:

```dotenv
ASFC_DB_HOST=127.0.0.1
ASFC_DB_PORT=5433
ASFC_DB_NAME=asfc
ASFC_DB_USER=asfc
ASFC_DB_PASSWORD=your_local_password
ASFC_OUTPUTS_DIR=outputs
```

The example port 5433 must match your Docker host port. Use the actual host/port when
PostgreSQL runs elsewhere. Real passwords and `.env` remain ignored by Git.

CLI invocations load an optional `.env` from the current directory only. They never
search parent directories or legacy project directories. Only `ASFC_*` keys are loaded;
already-set process environment variables win. Loading is scoped to the invocation,
so Python callers of `main(...)` do not retain dotenv-added variables afterward.
`--env-file path/to/local.env` selects a required file; `--no-env` disables dotenv.
Library settings still do not load dotenv implicitly. `--outputs-dir path` overrides
`ASFC_OUTPUTS_DIR`.

PostgreSQL must already be running, ASFC migrations applied, and candles present for
the entire evaluation range plus warmup. This command does not create tables, sync
exchange data, or write run/trade records to the database. It reads candles and funding
in one repeatable-read, read-only transaction, closes the session and disposes the pool,
then computes the backtest and publishes its report. Only ASFC market-data tables are
queried; legacy directories/databases are not automatically reused.

Strict perpetual configurations require the expected funding schedule, provenance and
historical mark prices, and load funding from the database. The current data loader's
`assume_zero` mode does not query funding and supplies an empty funding list; the report
records the assumption and lack of completeness verification. Spot has no funding.

## Validate without running

```powershell
python -m cli --config backtest_configs/rsi/v3/perpetual_long_short_2x_sl4_tp8.yaml --check
asfc --help
```

`--check` verifies YAML merging, strategy/version parameters, protection settings and
minimum warmup. It does not read dotenv, connect to PostgreSQL, inspect data coverage,
or create output files. It therefore does not prove that the configured data is stored.

## Output

Successful commands print one JSON line, suitable for PowerShell `ConvertFrom-Json`:

```json
{"status":"completed","run_id":"...","output_dir":"...","strategy":"rsi","version":"v3","trade_count":12,"net_pnl":"80"}
```

The values above are illustrative. `output_dir` contains the ten-file bundle described
in [reporting.md](reporting.md). On Windows the path may have the extended-length
`\\?\` prefix; it is an actual filesystem path, including in the JSON string.
Diagnostics and human-readable failures go to stderr. Database driver exceptions and
credentials are not printed. The CLI has no interactive prompts.

| Exit code | Meaning |
| --- | --- |
| 0 | Report completed, or `--check` passed |
| 2 | Argument, YAML/strategy or environment configuration error |
| 3 | PostgreSQL connection/query/schema error |
| 4 | Missing or invalid market/funding data |
| 5 | Other execution/report/file failure |
| 130 | Interrupted by the user |

## Verification

Offline tests cover both Python entry points, argument errors, validation without a DB,
dotenv precedence/cleanup, credential redaction, disposal on error and a full mocked-DB
report smoke run. PostgreSQL integration tests migrate and seed isolated schemas, run
spot and strict-funded perpetual backtests through the real repository and engine, and
verify the transaction's read-only/repeatable-read state and complete reports. These
run in the existing PostgreSQL CI job. Offline CLI smoke tests run on Ubuntu and Windows.
Clean wheel installation also checks the bundled defaults and both installed module and
console entry points from outside the checkout.
