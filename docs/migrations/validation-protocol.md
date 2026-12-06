# BTC configuration migration and validation protocol

Approved evaluation window: 2024-01-01 00:00 UTC inclusive through
2026-11-01 00:00 UTC exclusive. October 31 is fully included. Only BTC spot and
USDT perpetual hourly candles are in scope. ETH, SOL and Donchian remain in the
legacy backup but are not migrated or executed.

## Inventory

`backtest-config-map.json` records every original legacy YAML and existing new-layout
example: source path/hash, original evaluation dates, approved replacement dates,
canonical target/hash, and migration/duplicate/exclusion/block status.

- Legacy files: 1,225 (876 backend, 349 backend_dev).
- Existing new-layout illustrative examples: 18.
- Canonical executable configurations: 637.
- Excluded source files: 588 (non-BTC or Donchian).
- Duplicate source files: 17; aliases point to one canonical execution.
- Blocked source template: 1. `backend/config/examples/btc_perpetual_1h.yaml`
  intentionally has no audited strict funding schedule and no warmup. Its original
  backend combined-strategy slot is also not a usable production implementation.
  The migration does not silently replace its funding policy or invent provenance.

Periods are intentionally normalized to the approved evaluation window; old
historical report numbers generated over different periods are not direct references.
Leverage strings become validated integers; strategy defaults are resolved; numeric
spelling is normalized only for semantic deduplication. No legacy source is modified.
Existing short illustrative YAMLs remain available for integration tests, with their
full-window migrated counterparts enrolled in the execution mapping. Dynamic sweep
combinations that were never materialized as YAML files are not expanded in this job.

## Reproduction

Run from the repository after installing the project. Commands that access PostgreSQL
load the root working-directory dotenv using the same scoped policy as the CLI.

```powershell
python -m report_jobs.migrate_configs
python -m report_jobs.prepare_btc_data --sync
python -m report_jobs.validate_backtests --representatives --workers 2
python -m report_jobs.validate_backtests --workers 4
python -m report_jobs.verify_bollinger_diagnostics --workers 2
python -m report_jobs.analyze_validation
```

Without `--sync`, the data command is read-only and writes a coverage/fingerprint audit.
Data begins at 2023-12-27 20:00 UTC to include the largest required 100-hour warmup.
Each market needs 24,940 candles: 24,840 evaluation candles and 100 warmup candles.
Each individual backtest receives only its own configured warmup prefix (14, 34 or 100).
Synchronization upserts ASFC market-data tables and never deletes existing history.
Legacy DB tables, configuration files and implementation directories remain untouched.

All executable perpetual configurations explicitly use `assume_zero`: the loader
supplies no funding events, and the reports flag the assumption. This is not a
funding-inclusive profitability study. Strict spot configs require no funding.

## Comparison

The new engine and the appropriate unchanged legacy engine receive the same exact
Decimal candles, funding events and normalized request. RSI uses the old backend;
MACD, combined and Bollinger strategies use the established backend_dev implementations
and its protective engine where appropriate. Legacy code is imported only by the explicit
offline reference bridge, never by production `src/` modules. Constructor-only default
fields absent from older signatures are removed only when they represent that same
implicit legacy default (e.g. dynamic Bollinger middle).

Compared fields include:

- Completed-trade count and every common trade field (timestamps, side, quantity,
  entry/exit prices, fees/funding, PnL/return, duration, exit reason and liquidation).
- Every common hourly equity field and daily aggregation field.
- Order count, remaining open-position fields and shared summary statistics,
  including restored trade statistics, drawdown timing, Calmar and hold benchmark.

Numeric tolerance is absolute 1e-8 or relative 1e-18, whichever is larger. Timestamps,
sides, reasons and categorical values compare exactly. Hourly-versus-daily Sharpe,
volatility and Sortino definitions are classified separately; exposure, liquidation rate,
initial risk/R and other new-only fields have no old counterpart. A matching status
never claims those deliberately different/new metrics are numerically identical.

## Artifacts and analysis

`outputs/migration-validation/` is ignored by Git and contains:

- `data_snapshot.json`: exact full-coverage data fingerprints.
- `representatives.jsonl`: one successful reference comparison per version.
- `runs.jsonl`: per-config status, elapsed time, summary, report paths and first differences.
- `bollinger_diagnostics.json`: supplemental comparisons of every legacy Bollinger counter, deferred-entry timestamp and signal-band snapshot, merged by matching config/data/run identity in final analysis.
- `runs/<strategy>/<version>/<YAML>/<run>/`: each complete ten-file report bundle.
- `references/<config hash>.json.gz`: exact old request, metrics, trades, equity and daily data.
- `analysis/all_config_metrics.csv`: all configuration/summary fields plus streamed
  trade-R, exit-reason, fill, equity-extrema and daily-distribution diagnostics.
- `analysis/metrics_by_version.csv`: every numeric field's defined/null counts and
  min/median/max by strategy/version.
- `analysis/analysis.json` and `analysis.md`: overall audit and version-level findings.

Final analysis refuses to publish a complete batch until every canonical configuration
has a completed record. It independently verifies all nine payload checksums per bundle,
fill-to-trade links, fee totals, daily PnL/trade counts and completed-trade net PnL.
Repeated runs append their ledger; the latest record per canonical hash is used.
`--partial` explicitly labels an interim analysis incomplete and skips the full audit.
`--resume` is only for the same unchanged data/code experiment and skips completed
records with existing output/reference paths and matching YAML bytes. Use a new output
root if data or implementation changes; cached completion is not proof of equivalence
across revisions.

This is descriptive analysis of an in-sample parameter grid. Market type, leverage,
direction, warmup, costs and allocation differ between configurations. The maximum
observed return is not evidence that a version is universally better or robust out
of sample. Final legacy removal remains a separate reviewed step after these checks.

## Executed validation (2026-12-06 UTC)

All 637 canonical configurations completed over the approved real BTC window. Every
common ledger, equity, daily and shared-summary comparison matched within the documented
tolerance. All 88 Bollinger diagnostic comparisons also matched. The independent final
audit reported zero checksum, fill-link, fee, daily/trade-PnL or snapshot-fingerprint errors.
The canonical executions produced 637 ten-file bundles (6,370 files); 18 pilot bundles
are retained separately through their representative-run ledger.

The full numerical outputs stay under ignored `outputs/`; they are not committed.
`analysis/interpretation_ko.md` explains the findings in Korean, and
`analysis/all_metrics_by_version.md` displays all 1,620 version/metric distribution rows.
`analysis/normalized_benchmark.csv` additionally expresses the hold benchmark at common
100% allocation: `reported_hold_return_pct * 100 / effective_allocation_pct`. This is an
analysis-only diagnostic; it does not change legacy-compatible engine/report results.

Observed parameter-grid results: 33 positive and 604 negative configurations; 47
configurations contained at least one liquidation. Highest observed return was about
41.81%, with about 46.07% maximum drawdown. No configuration exceeded the common
full-allocation hold benchmark (about 82.84%-83.11% across the stored market/cost variants).
These are descriptive in-sample outcomes, not claims about future performance.

Validation checks: 615 offline tests passed, with 18 PostgreSQL-marked tests excluded
from that run; the full historical research runs themselves used the real ASFC DB.
Ruff, formatting, strict mypy, source/wheel builds and clean installation checks passed
(57 project modules and 12 dependency imports). No legacy implementation was modified.
Source/YAML byte hashes reflect the audited checkout's line endings; canonical config
identities use normalized semantic values for stable deduplication.
