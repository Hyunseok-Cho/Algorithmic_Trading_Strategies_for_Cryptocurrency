# Reproduce a BTC research experiment

Run commands from the repository root with its Python 3.12+ virtual environment
active. Install with `python -m pip install -e ".[dev]"`. The installed application
is `asfc`; research jobs run as `python -m report_jobs.<job>` from a checkout.

## Configure the database

Copy `.env.example` to `.env` once, set a private password and choose an unused
host port (the example uses 5433). Keep the file local. CLI and research jobs load
ASFC settings from the current directory's `.env`; library APIs and Alembic do
not load it implicitly. Existing process variables take precedence.

The committed PostgreSQL template is independent of the legacy directories:

```powershell
docker compose --env-file .env -f config/compose.postgres.yaml config --quiet
docker compose --env-file .env -f config/compose.postgres.yaml up -d --wait db
```

Start Docker Desktop first on Windows. A missing `dockerDesktopLinuxEngine` pipe
means the Docker engine is unavailable. The template exposes only localhost and
stores data in the `asfc_postgres_data` named volume. It uses the same project and
volume names as the prior local ASFC example. A pre-existing PostgreSQL volume
keeps its original database/user/password; changing `.env` does not reset them.
`docker compose ... down` retains the volume; do not add `--volumes` when preserving data.

## Apply the schema

Load the same `.env` explicitly while invoking Alembic. In PowerShell:

```powershell
@'
from alembic import command
from alembic.config import Config
from cli.backtest import environment_file

with environment_file(None, False):
    command.upgrade(Config("alembic.ini"), "head")
'@ | python -
```

Alternatively export the `ASFC_DB_*` process variables and run
`python -m alembic upgrade head`. The migration creates ASFC market, candle and
funding tables with a separate migration history. It does not import old data.

## Load and audit the research data

For a fresh database, funding acquisition upserts actual historical rates and
settlement marks, and candle acquisition covers all current configurations:

```powershell
python -m report_jobs.prepare_funding
python -m report_jobs.prepare_btc_data --sync --output outputs/data-audit/data_snapshot.json
```

Public exchange requests require internet access and no private exchange key.
The pinned funding schedule must agree with downloaded history. A changed history
is rejected for review rather than silently replacing the pinned schedule.
Acquisition upserts ASFC data; it does not delete existing records.

To audit existing data without downloading:

```powershell
python -m report_jobs.prepare_btc_data --output outputs/data-audit/data_snapshot.json
```

The experiment evaluates 2024-01-01 inclusive to 2026-11-01 exclusive (UTC).
Expected coverage per market is 24,940 hourly bars: 100 warmup bars beginning
2023-12-27 20:00 UTC plus 24,840 evaluation bars. Perpetual data has 3,105 actual
funding events with historical settlement mark prices. Spot has no funding.
Audits reject gaps and compare data fingerprints when an existing snapshot is reused.

## Select and execute a YAML

Use the 1,000 committed configurations as the experiment definition. Filenames
describe inputs; actual YAML values determine execution. Do not mix historical
excluded sweeps with the current inventory.

```powershell
python -m cli --config backtest_configs/bollinger_mr/v1/fut_long_1x_dynamic.yaml --check
python -m cli --config backtest_configs/bollinger_mr/v1/fut_long_1x_fixed.yaml
python -m cli --config backtest_configs/rsi_macd/v5/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml
```

`--check` does not inspect the database. A real run reads an isolated, read-only
database snapshot and publishes ten output files in a unique directory. It does
not download data. Inspect the returned `output_dir`, `summary.json` and
`effective_config.yaml` before comparing results. See [CLI](cli.md) and
[reporting](reporting.md) for all options, exit codes and file fields.

## Validate the full inventory

Choose a new output directory for a new code/configuration/data experiment:

```powershell
python -m report_jobs.audit_research_scope --output outputs/research-scope
python -m report_jobs.prepare_btc_data --output outputs/research-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --output outputs/research-validation
python -m report_jobs.analyze_validation --output outputs/research-validation
python -m report_jobs.summarize_taker --output outputs/research-validation
```

After interruption, use the same execution command with `--resume` only if inputs
are unchanged. The schema-4 resume gate checks the latest record, current model/auditor
fingerprints, configuration identity and saved report/reference integrity. Failed
or stale records are not accepted as successes. Do not edit runtime or
`report_jobs/*.py` code during a batch; their fingerprints bind the verdict.

Funding and configuration generation are setup/research changes, not mandatory
steps before every run. Do not run `standardize_configs` or migration expansion
commands merely to validate the already committed inventory.

`analysis/analysis.json` is authoritative only when `complete`, `audit_completed`
and `validation_passed` are true for the expected inventory. A `--partial` analysis
is progress only. Strategy/version selection creates its own execution inventory;
a successful 15-case selected audit does not establish a successful 1,000-case run.
Keep an environment/version snapshot alongside the outputs: dependency ranges in
`pyproject.toml` do not lock every installed package, and model fingerprints do not
hash third-party dependency source.

Current validation uses `audit_schema: 4` and `validation_kind: report_integrity`.
It checks report/configuration/data identity, payload checksums, typed diagnostics
and accounting invariants. It does not claim numerical parity with another engine.
Schema-3 output directories belong to the archived pre-removal experiment; do not
reuse them for current execution or publication. See the
[removal record](../migrations/legacy-removal.md) for historical reproduction.

## Read and compare results

- `analysis/README.md`: overview of version distributions and links.
- `analysis/all_config_metrics.csv`: all configurations, parameters and result fields.
- `analysis/metrics_by_version.csv`: numeric distributions by version.
- `analysis/strategies/<family>/<version>.md`: parameter sets and full metric tables.
- Per-run bundles: trades, fills, hourly equity, daily statistics and diagnostics.

Compare identical market, direction, leverage, initial equity and intended sizing
first. Version maxima are selected from unequal grids; they are descriptive
in-sample results, not controlled causal comparisons or out-of-sample guarantees.
Bollinger V5/V6 and combined V6 change sizing, so equal leverage does not imply
equal notional exposure. Include fees, signed funding, drawdown, volatility,
Sharpe/Sortino, exposure, liquidation rate and trade-level R alongside return.
Undefined metrics remain null; do not replace them with zero or rank them as valid.

## Troubleshooting

| Symptom | Check |
|---|---|
| DB connection error | Docker/DB is running; `.env` host/port and existing credentials match. |
| Missing ASFC table | Apply migrations with the same `.env` as the CLI. |
| Missing candles/funding | Audit the full period including warmup; sync explicitly if needed. |
| Funding checksum error | Restore the reviewed LF-byte schedule and matching YAML hash; do not bypass verification. |
| Stale validation/cache | Use a new experiment output directory after a code/config/data change. |
| YAML validation error | Check strict integer leverage, version-specific protection and unknown keys. |
| Large report tables | Open the per-version files or CSV instead of one huge Markdown table. |

The execution and liquidation approximations in the protocol remain applicable.
Archived migration parity validates agreement with a reference simulator; current
report-integrity audits validate the produced bundles. Neither is an audit of
real Binance fills or liquidation behavior.
