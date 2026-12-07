# Report outputs

`reporting.ReportService` runs a validated YAML configuration against caller-supplied
candles/funding and publishes a complete report bundle. It performs no exchange calls,
implicit data sync, database migrations, or dotenv loading. The CLI connects this API to PostgreSQL; see [cli.md](cli.md).
Historical parity evidence is archived; current exports require only the production packages.

## Python API

```python
from data import load_backtest_data
from reporting import ReportService
from settings import load_config

path = "backtest_configs/rsi/v3/fut_ls_2x_sl4_tp8.yaml"
defaults = "config/defaults.yaml"
config = load_config(path, defaults_path=defaults)
# repo is your configured database repository; include configured warmup data.
candles, funding = load_backtest_data(repo, config)
destination = ReportService("outputs").run(
    path, candles, funding=funding, defaults_path=defaults,
)
print(destination)
```

Alternatively, `build_report(result, requested_config=..., source_config=...,
candles=..., funding=...)` enriches a completed engine result, and
`ReportService(...).export(report)` writes it. `source_config` is a
`guardrails.reporting.SourceConfig` containing the YAML basename and SHA-256 of
its original bytes. Supplied input data must match the engine fingerprint; changing
candles/funding after execution is rejected. Re-export a saved enriched result with
`ReportResult.model_validate_json(...)` and `ReportService.export(...)`; no market
or source YAML files are required for that operation.

## Directory layout

```text
outputs/<strategy>/<version>/<encoded YAML stem>/
  <UTC creation time>_<run UUID>_<export suffix>/
    effective_config.yaml
    result.json
    summary.json
    trades.csv
    fills.csv
    equity_curve.csv
    daily_statistics.csv
    diagnostics.json
    report.xlsx
    manifest.json
```

The original YAML name and byte hash remain in the report. Source directories and
absolute YAML paths are not embedded. Components are encoded and bounded for Windows;
reserved device names are escaped. Windows output paths use extended-length syntax
when needed. UUIDs separate independent runs; export suffixes also separate repeated
exports of the same stored result. Existing results are not overwritten.

Files are first written to a sibling staging directory and published by a directory
rename only after all writers succeed. Failure removes that export's staging files;
cleanup failures are attached to the original exception. This is publication atomicity,
not a power-loss durability guarantee. No database run-history tables are added here.

## Bundle contents

| File | Contents |
| --- | --- |
| `effective_config.yaml` | Full applied common settings and resolved strategy defaults, including effective allocation. Reloadable with no defaults file. |
| `result.json` | Typed report envelope: engine result, enriched summary/curve/trades, daily statistics, diagnostics, requested/effective configuration, run/code/schema/package/model metadata, metric policies, and data provenance. |
| `summary.json` | Run ID, all common performance/risk statistics, strategy counters, N/A reasons and metric policy. |
| `trades.csv` | One completed round trip per row, including entry/exit, costs/funding, net return, SL risk/R and optional Bollinger middle-band columns. |
| `fills.csv` | One execution per row, with fill number and trade number linking entries, partial exits and final exits. Open-position fills link to `open_position.trade_number`. |
| `equity_curve.csv` | Initial equity plus every evaluation candle close: equity, cash, margin, unrealized PnL, rolling peak, drawdown and drawdown percentage. |
| `daily_statistics.csv` | UTC date, opening/ending equity, PnL, return, completed trades, observed hours and partial-day flag. |
| `diagnostics.json` | Input counts/coverage/fingerprint, funding verification state, strategy counters, full band snapshots/deferred-entry timestamps, assumptions and warnings. |
| `report.xlsx` | Summary, RiskAnalysis, Parameters, Trades, Fills, EquityCurve, DailyStatistics, Diagnostics and Assumptions sheets; equity and drawdown charts. |
| `manifest.json` | Run/creation/code/schema/model/package/source/data identity plus byte sizes and SHA-256 for the other nine files. The manifest does not recursively hash itself. |

No HTML or PNG generation is included in this stage. Excel's Diagnostics sheet contains
compact counts and data-quality fields; full diagnostic time series live in JSON to
avoid Excel's 32,767-character cell limit. CSV files retain headers even when there are
no trades/fills. Optional ratio values are JSON null, blank CSV cells, and Excel `N/A`.
JSON/CSV preserve Decimal strings; Excel numeric cells have roughly 15 significant
digits. Text is prevented from becoming executable spreadsheet formulas. Excel row
limits are checked before publication; split excessively long experiments if necessary.

## Restored legacy statistics

The enriched summary retains all core `Performance` fields and adds:

- Realized net PnL, gross PnL including unrealized PnL, and uncapped price PnL.
- Long/short, winning/losing/breakeven and open-position counts.
- Total profit/signed total loss, best/worst and mean winning/losing PnL,
  median trade PnL, mean trade/winning/losing returns and net expectancy.
- Mean holding seconds, calendar days, trades per calendar/active day and win/loss streaks.
- Maximum percentage-drawdown peak/trough timestamps and longest underwater seconds.
- Sortino, Calmar, compound annual return, and unlevered Buy & Hold ending equity,
  return and strategy excess return in percentage points.
- N/A reasons and applicable strategy-specific diagnostic counters.

Legacy aliases are normalized: `completed_trades` is `trade_count`, `sharpe` is
`sharpe_ratio`, `annualized_volatility_pct` is `volatility_annual_pct`, `sortino` is
`sortino_ratio`, `calmar` is `calmar_ratio`, and `settlement_rounding_residual` is
`settlement_residual`. Existing `realized_gross_pnl` excludes unrealized PnL;
`gross_pnl` includes it, so they are not aliases.

Sharpe, volatility and Sortino use hourly returns/8760 periods per year, unlike the
legacy daily/365 implementation. Sortino uses the RMS of negative hourly excess
returns relative to the hourly risk-free rate, including zero contributions from other
hours. Calmar uses compound annual return / maximum percentage drawdown and is null
for periods under 365 days, zero drawdown, or nonpositive ending equity. Definitions
and N/A reasons are embedded in every result. See [risk-metrics.md](risk-metrics.md)
for the existing Sharpe, exposure, liquidation and trade-R definitions.

The benchmark is an unlevered long hold on the same price series, using the effective
allocation and entry/exit costs. It excludes funding and liquidation even for futures.
This preserves the old hypothetical comparison rather than claiming exchange realism.
Trade statistics include only completed positions; open/partial positions still contribute
to account PnL, exposure, costs and the equity curve. `realized_pnl` follows the legacy
account reconciliation expression (realized gross minus all booked fees plus all booked
funding), including costs/funding already booked to a still-open position.

Daily equity at midnight closes the preceding UTC day. Completed trades exiting at
midnight belong to the new date, except final evaluation-end exits are clipped to the
preceding microsecond, preserving the legacy counting convention. A partial first/last
day is flagged and is not annualized as a complete day. Daily return is null when its
opening equity is zero.

Bollinger diagnostics preserve deferred-center counts, affected trades and deferred
trades eventually closed profitable; applicable short/long stop counts, skipped signals
and remaining skip counters; and signal/target middle prices. Fixed-middle targets are
anchored to the entry signal. Dynamic target-middle fields are only known for signal
exits; protective/final exits leave those fields null. RSI/MACD reports have no Bollinger
counters and use null middle columns in the common trade CSV schema.

## Reproducibility and validation

Engine results store the exact ordered candle/funding fingerprint, resolved strategy
parameters, actual strategy class and immutable diagnostics. Reports record the requested
configuration separately from the expanded/effective one. Runtime source hashes cover
ASFC feature packages, settings and guardrails; they do not capture external injected
strategy source or third-party dependency source. Commit and tracked-dirty state may be
null outside a Git checkout. Package version may be `unknown` when not installed.

Tests cover the hand-calculated 1000 -> 1080 USDT 2x/SL/TP example, win/loss statistics,
partial/open trades, UTC day boundaries, one-year Calmar/Sortino, diagnostics, exact
serialization, CSV/Excel contents and charts, manifest hashes, non-overwriting exports,
input-fingerprint mismatch and failure cleanup. Each of the 18 versions also runs a
one-month stored-data/YAML-to-report integration on synthetic candles. Report outputs
run in CI on Ubuntu and Windows. The completed pre-removal historical parity is archived separately. Current
research batches audit report integrity without executing retired implementations;
see [the removal record](../migrations/legacy-removal.md).
