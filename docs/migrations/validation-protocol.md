# BTC taker backtest protocol

Evaluation: 2024-01-01 00:00 UTC inclusive to 2026-11-01 00:00 UTC exclusive.
October 31 is fully included. Scope: BTC spot and USDT perpetual, one-hour bars;
RSI, MACD, RSI+MACD and Bollinger mean reversion only.

The final current experiment passed all 1,000 reference comparisons and full
schema-3 audits on 2026-12-07. See the [validation record](../research/final-validation.md)
for exact fingerprints/checks and the [comparison report](../research/strategy-comparison.md)
for results and controlled comparisons. Older partial/superseded output directories
are not the current experiment evidence.

## Fixed experiment

- 1,000 unique configurations after applying the selected follow-up conditions.
  RSI+MACD V4-V6 each have 15 cases: directions long/short/long-short x leverage 1-5.
  Long protection is SL4/TP12; short protection is SL2/TP4. V4 locks both sides after
  SL/TP until RSI resets; V5/V6 lock shorts only and do not lock long reentries.
  The former V5 SL/TP/lock sweep is excluded from the current scope.
  Historical matched-allocation comparisons for Bollinger V1-V4 are excluded;
  matched Bollinger sizing belongs to V5/V6.
  See runtime-scope-audit.md for exact decisions and historical validation scope.
- Common warmup: 100 hourly bars, starting 2023-12-27 20:00 UTC.
- Initial equity: 1,000 USDT; retain each strategy's direction, leverage, SL/TP
  and version-specific parameters. V6 matched-notional sizing remains intentional.
- Market taker scenario, no BNB/VIP discount: spot 0.1%, perpetual 0.05% per fill.
  `config/binance_taker.yaml` records rates and official source links. These are
  fixed research assumptions, not an audited historical account fee schedule.
- Slippage: 5 bps adversely per fill. This is a research assumption, not a Binance fee.
- Perpetual funding: strict, 3,105 actual Binance settlement timestamps/rates and
  historical settlement mark prices. Public history is upserted into ASFC only.
- A small hash-pinned shared schedule prevents thousands of timestamps being
  repeated in every YAML. Times are not rounded to hourly candles.
- Short YAML names encode market, direction, leverage and protective stops/targets;
  `p2`, `p3`, etc. distinguish remaining parameter variants within the same folder.
  The YAML contents, not filenames, define the run.

## Reproduce

Install the project and configure the local `.env` as described in development docs.
From the repository root:

```powershell
python -m report_jobs.audit_research_scope --output outputs/final-scope-audit
python -m report_jobs.prepare_btc_data --output outputs/final-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --output outputs/final-validation
python -m report_jobs.analyze_validation --output outputs/final-validation
python -m report_jobs.summarize_taker --output outputs/final-validation
```

The candle audit is read-only unless `--sync` is explicitly added. Funding sync
upserts without deleting data. Re-running funding acquisition preserves an unchanged
pinned schedule; changed history fails for review. Use a fresh output root whenever
source code, fees, data or other experiment assumptions change. Resume only an
unchanged experiment. Initial database/funding acquisition and configuration generation
are separate setup changes; see [the research workflow](../guides/research-workflow.md).
Do not regenerate the committed YAML inventory before an ordinary validation run.
The batch already compares Bollinger diagnostics; a separate diagnostic rerun is
not required after a complete fresh batch.

## Evidence and limits

`backtest-config-map.json` indexes small `config-map/part-*.json` files (150 records
per part), with one provenance record per line for GitHub review.
It maps original source hashes and dates to canonical configs. ETH, SOL and Donchian
are excluded. One obsolete example template remains blocked; it has no valid
production strategy/warmup and is not an executable research configuration.

Each config produces its own ten-file report bundle. Reproducible outputs, bulky
ledgers, full result matrices and downloaded funding history remain Git-ignored.
`analysis/all_config_metrics.csv` retains every config's metrics; per-version metric
ranges and per-run fills/trades/hourly/daily series remain available in outputs.

The untouched legacy engines receive the same new experiment inputs for migration
parity, including funding. Directional RSI+MACD V4 is a new extension compared with
the explicitly labelled legacy V5 both-lock adapter; its historical V4 did not
support asymmetric SL/TP. This verifies the declared reference behavior, not equality
with historical reports that used different periods, warmup or zero funding.
Risk metrics intentionally use hourly returns rather than the old daily definition.

This is not a full Binance matching-engine simulator: fees are quote-equivalent;
minimum quantity/notional filters, order book depth, partial fills and latency are
not simulated. Funding cash flow is currently booked to position margin; Binance
deducts payments from available futures balance first and then position margin
when insufficient (https://www.binance.com/en/support/faq/detail/360033525031).
This affects exact wallet/liquidation equivalence when free cash remains. Liquidation still uses trade OHLC and fixed maintenance/liquidation
rates rather than historical mark OHLC and bracket rules. Intrabar liquidation/SL/TP
ordering is conservative and cannot be resolved from hourly OHLC alone. These limits
must accompany results; funding inclusion does not remove them.

Grid maxima are in-sample selections, not out-of-sample evidence. Compare matched
market/direction/leverage settings and report return, drawdown, exposure, turnover,
fees and signed funding together. Never tune the model to force one strategy to win.

## Complete Bollinger V4 sweep

`backend_dev/run_bollinger_skip_sweep.py` generated requests at runtime. YAML-only
inventory missed these combinations. `report_jobs.expand_bollinger_v4` materializes
all 360: direction short_only/long_short x leverage 1..5 x short SL 2..10 x skip 0..3.
Each uses 100% allocation, period 20, deviations 2, dynamic middle and no long SL.
Names include the skip count, e.g. `fut_ls_3x_ssl6_skip2.yaml`. Synthetic mapping
records identify the legacy script and its parameter tuple rather than pretending
that an original YAML existed. The generation job is repeatable without duplicates.

```powershell
python -m report_jobs.expand_bollinger_v4
python -m report_jobs.prepare_btc_data --output outputs/bollinger-v4-validation/data_snapshot.json
python -m report_jobs.validate_backtests --strategy bollinger_mr --version v4 --workers 8 --output outputs/bollinger-v4-validation
python -m report_jobs.analyze_validation --output outputs/bollinger-v4-validation
python -m report_jobs.summarize_taker --output outputs/bollinger-v4-validation
```

A selected run writes `execution_inventory.json` into its output directory. Analysis
requires every selected case, not every unrelated repository configuration. Resume
rejects a changed selected scope. The 360-case V4 output supersedes the earlier
19-case V4 subset; the earlier results of other strategy versions remain separate.

## Cross-platform byte integrity

Schedules are SHA-256 pinned as exact bytes. Windows CRLF bytes previously differed
from Git's normalized LF blob, causing Linux CI failures despite local passes.
`.gitattributes` now pins `config/funding/*.json` to LF on all platforms, the producer
writes UTF-8 bytes with LF, and YAML hashes reference those bytes. The checksum
validation remains strict; tampered schedules still fail. Configuration tests run
on both Ubuntu and Windows, with an explicit LF-byte regression test.

## Authoritative validation and cache provenance

Only a full audit can set `validation_passed: true`. `--partial` is a progress
view with `audit_completed: false`; it cannot be published. Full validation
requires an approved data snapshot and matches ledger summaries and identities
against typed result/summary/manifest files, effective/requested configurations,
source inventory, exact payload checksums and the legacy reference checksum.

Comparison schema 3 records `validation_sha256` for the legacy implementations
and validation tools, independently of the production model fingerprint. Resume
uses only the latest record per configuration, verifies cached report/reference
integrity, and retries failed, mismatched or stale attempts. Its input cache also
separates evaluation windows and funding schedules. A diagnostic supplement may
refresh comparison provenance, but cannot overwrite summaries or revive a latest
failed attempt. Batch, diagnostic and full-audit failures return a nonzero exit
code; partial progress is not a successful authoritative audit.

New authored YAMLs must be enrolled by `standardize_configs`; it now registers
new sources and verifies that canonical and enrolled counts agree. Source digests
are captured before rewrites and obsolete input files are removed only after the
updated inventory has been written.

Existing schema-2 results are historical evidence, not silently upgraded schema-3
verdicts. They must be revalidated/rerun before publication with the stricter tools.
This changes the validation contract, not the trading model or its prior returns.
