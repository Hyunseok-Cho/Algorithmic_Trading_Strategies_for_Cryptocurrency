# Guardrails and configuration

`config/defaults.yaml` contains shared research assumptions. `backtest_configs/<strategy>/<version>/` contains per-run overrides. Market, direction, leverage, SL, and TP belong in filenames rather than additional directories. Filenames are descriptive only; YAML content controls execution.

## Loading

Run from the repository root after installing `.[dev]`:

```python
from settings import RuntimeSettings, effective_config, load_config

config = load_config("backtest_configs/rsi/v1/spot_long_1x.yaml")
print(effective_config(config))
runtime = RuntimeSettings()
```

Relative input and defaults paths resolve from the current working directory. Supply `defaults_path=` explicitly from other directories, or `defaults_path=None` for a complete standalone YAML. Missing defaults are errors rather than silently ignored files.

Precedence is shared defaults followed by run overrides, then full validation. Nested mappings merge recursively; lists, scalars, and explicit `null` replace defaults. Unknown top-level fields, duplicate YAML keys, aliases, merge keys, custom tags, non-mapping documents, excessive nesting, and files over 1 MiB are rejected. Numeric decimal YAML scalars are preserved as strings before model validation to avoid binary floating-point loss.

`effective_config` produces a YAML snapshot of the validated configuration, including defaults, UTC timestamps, and exact decimal strings. It does not write files or create directories.

## Types and rules

- `Leverage`: strict integer 1 through 5. Use `leverage: 2`, not `"2"`, `2.0`, or a boolean.
- Markets: `spot` and `perpetual`; the `Symbol` enum currently permits only `BTC/USDT` and `BTC/USDT:USDT` respectively. When adding assets, extend the enum and market mapping and add a migration updating the database market constraints. USDT-settled markets and hourly candles are supported by this configuration contract.
- Spot requires long-only and leverage 1. Perpetual supports long-only, short-only, and both directions, with isolated one-way positions.
- Evaluation timestamps require a timezone, normalize to UTC, align to hourly boundaries, and use an exclusive end after the start.
- Capital must be positive; allocation is a percentage in (0, 100]; fee rates are fractions in [0, 1); slippage uses basis points in [0, 10000). All numeric model fields reject non-finite values.
- Shared SL/TP percentages are in (0, 100), or `null` to disable. RSI v2 requires SL without TP; RSI v3 requires both. Strategy-specific risk parameters remain separate.
- Declared strategy versions: RSI v1-v3, MACD v1-v3, RSI+MACD v1-v6, and Bollinger v1-v6. All 18 declared strategy versions are implemented in the production registry.
- Funding timestamps, when supplied, must be timezone-aware, unique, ordered, and inside the evaluation interval. The data loader and engine check strict funding coverage and historical settlement marks; the strategy validates minimum warmup. Configuration parsing alone cannot establish data completeness.
- Strategy parameters accept JSON-compatible values and are validated by the version-specific strategy schema during CLI checks and execution.
- Candle records validate positive prices, nonnegative volume, UTC timestamps, and OHLC bounds. Sequence coverage and duplicate checks belong to data migration.

Pydantic models reject extra fields and field reassignment. Nested strategy parameter dictionaries are not deeply immutable: callers should not mutate validated input. Constrained type aliases enforce validation only when used through a Pydantic model or `TypeAdapter`.

## Risk reporting benchmark

`risk_free_rate_annual` is an effective annual fraction (default `0`), e.g. `"0.03"` for 3%. It changes the Sharpe reporting benchmark but does not accrue cash interest. See [risk-metrics.md](risk-metrics.md) for annualization and all risk-statistic definitions.

## Runtime settings

Runtime settings are separate from trading assumptions. `ASFC_OUTPUTS_DIR` (default `outputs`) and `ASFC_LOG_LEVEL` (default `INFO`) are read when `RuntimeSettings` is constructed. Output paths are resolved without creating directories. Library settings do not automatically load dotenv; the CLI and research jobs explicitly load the current directory's `.env` within an invocation. Database credentials are managed separately by `DatabaseSettings` using `ASFC_DB_*`; see [data-database.md](data-database.md).

## Validation

```powershell
python -m pytest tests/guardrails tests/config
```

Actions runs these tests as **Guardrails and configuration**, alongside the existing static, type, and installation checks. No exchange or database connection is required. All committed research YAMLs use the full 2024-01-01 through 2026-10-31 evaluation period. CI uses explicitly shortened synthetic fixtures, not alternate production YAML periods.

## Market-taker research profile

`config/binance_taker.yaml` defines explicit spot/perpetual fees used by
`python -m report_jobs.standardize_configs`. Every resulting YAML contains the
applied fee rates; common defaults do not override them. The current regular-user
scenario uses spot 0.1% and perpetual 0.05% per fill, without BNB/VIP discounts.
Slippage is a separately declared research assumption.

Perpetual YAMLs reference `config/funding/btcusdt_2024_2026.json` using
`funding_schedule: {path: ..., sha256: ...}`. This loader-only key expands to the
strict model's expected timestamps and provenance before validation. Its path is
relative to the YAML file, not the working directory. Checksum, symbol and
evaluation-window mismatches are rejected. Effective output snapshots contain the
resolved schedule and remain self-contained. Actual rates and settlement marks are
loaded from ASFC database records, not inferred from the timestamp schedule.

See [the full experiment protocol](../migrations/validation-protocol.md) for
reproduction, result layout and liquidation/execution approximation limits.
