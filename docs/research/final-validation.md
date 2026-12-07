# Final BTC validation record

Historical pre-removal numerical snapshot. The recorded schema-3 results remain
valid evidence for that revision; current schema-4 tools audit report integrity
without executing retired engines. See [the removal record](../migrations/legacy-removal.md).

Completed snapshot: 2026-12-07. The final current inventory, rather than a selected subset or a historical superseded grid, was executed from scratch and audited in full.

## Verdict

| Check | Result |
|---|---|
| Expected / recorded / completed | 1,000 / 1,000 / 1,000 |
| Matching reference comparisons | 1,000 |
| Failed latest records / differences / audit errors | 0 / 0 / 0 |
| Full audit completed / validation passed | true / true |
| Bollinger diagnostic comparisons | 441 |
| Missing supported in-scope configurations | 0 |

## Scope and input data

BTC/USDT spot and BTC/USDT:USDT perpetual, one-hour bars; evaluation 2024-01-01 inclusive to 2026-11-01 exclusive (UTC), 100 warmup hours, 1,000 USDT initial equity. Declared taker fees: spot 0.1%, perpetual 0.05% per fill; slippage 5 bps per fill. Perpetual funding uses actual settlement rates and historical mark prices.

| Family | Cases | Versions |
|---|---|---|
| RSI | 286 | V1, V2, V3 |
| MACD | 114 | V1, V2, V3 |
| RSI+MACD | 159 | V1, V2, V3, V4, V5, V6 |
| Bollinger mean reversion | 441 | V1, V2, V3, V4, V5, V6 |

- `BTC/USDT`: 24,940 candles from 2023-12-27T20:00:00+00:00 to 2026-11-01T00:00:00+00:00 exclusive; 0 funding events; coverage `complete`.
  Data SHA-256: `9eb998daf3591a03dffb0791aca1de4e42fe83fe8d0ee62a5b8aaac09c0ce5d4`.
- `BTC/USDT:USDT`: 24,940 candles from 2023-12-27T20:00:00+00:00 to 2026-11-01T00:00:00+00:00 exclusive; 3,105 funding events; coverage `complete`.
  Data SHA-256: `2ee9e3685970f1cffb6f228db8fd4147c9f219ea40aa44e50d2944a99874d5f5`.

## Provenance

Runtime source baseline: merged main commit `e516da84`. The batch ran while documentation was being edited, so tracked-dirty metadata may be true; runtime/validation Python and research YAML contents were held fixed. All accepted runs have the same model and validation fingerprints. The documentation commit is created after execution.

- Legacy source SHA-256: `20cf0b77fa2e2003d6a9568a203ee57e7c98651a78c2520ba07b1c42ac8e3c79`.
- Model source SHA-256: `c785a5c547750f6f07b93b60a803d460c9ae12b7e13a189c1c6c2563a973f3cc`.
- Validation source SHA-256: `ef1848512932a6cb08dc8bc23fe130e8179dfc41453cd6d47681a48b388f102e`.
- Execution inventory SHA-256: `d3e8807700d3ff9c7d85854951291c7fdf0eb3238b68d3effdd6fae016dd8cb7`.

Python 3.12.16; installed ASFC 0.0.2. The complete package-version snapshot is `outputs/final-validation/environment.json`. Dependency source is not part of the model hash; preserve that snapshot for reproduction.

## What was checked

Each configuration ran the new engine and the declared retained reference on the same candles, funding and normalized assumptions. The comparison checks trades, equity, positions and comparable summary fields. Numeric comparisons use absolute tolerance 1e-8 and relative tolerance 1e-18; timestamps, sides and reasons are exact.

The full schema-3 audit binds each ledger record to the current inventory, typed report and effective/requested configuration, approved data snapshot, model/validator fingerprints, reference checksum and exact payload checksums. Trade/fill links, PnL/fee/daily reconciliations, bundle integrity and Bollinger diagnostics were checked. No partial-analysis verdict or stale cached success was promoted.

RSI+MACD V4 directional protection is an explicit new extension; its five long-short cases use the labelled `legacy_v5_both_locks_for_directional_v4` adapter. This does not claim that original V4 supported asymmetric protection. V5/V6 use short-only locks and their own retained reference versions. V4 still locks both sides.

Intentional metric-definition differences remain: new volatility/Sharpe/Sortino use hourly returns/8760 rather than legacy daily returns/365. Exposure, liquidation rate and initial-risk/R metrics have no legacy counterpart; deterministic calculation/behavior tests validate them separately. Passing parity does not mean all new risk numbers are numerically identical to old daily statistics.

## Local checks

- 667 offline tests passed; 18 integration/network tests deselected.
- Ruff lint/format and strict mypy passed (113 type-checked source files).
- Wheel/source-distribution build and clean wheel installation passed.
- Clean installation verified 57 project modules, 12 dependency imports, `pip check`, module CLI and console CLI.
- Concrete documentation YAML paths, local Markdown links and the public PostgreSQL Compose template were checked.

These are local results. No remote CI success or separate disposable-PostgreSQL test run is claimed for this documentation branch. The historical batch itself queried the real ASFC database read-only.

## Evidence and reproduction

- `outputs/final-validation/analysis/analysis.json`: machine-readable full verdict and per-version metrics.
- `outputs/final-validation/analysis/analysis.md`: full audit summary.
- `outputs/final-validation/analysis/all_config_metrics.csv`: all configurations and result elements.
- `outputs/final-validation/analysis/metrics_by_version.csv`: numeric distributions and null counts.
- `outputs/final-validation/analysis/strategies/`: regenerated full per-version tables.
- `outputs/final-validation/runs/`: 1,000 independent ten-file bundles.
- `outputs/final-validation/references/` and `runs.jsonl`: comparison inputs and ledger.
- `outputs/final-scope-audit/scope_audit.json`: full included/excluded runtime scope evidence.

Large reproducible evidence remains ignored; the committed [comparison report](strategy-comparison.md) and four family reviews are compact snapshots. Follow [the workflow](../guides/research-workflow.md#validate-the-full-inventory) to reproduce them. Use a fresh output directory when code, configuration or data changes.

## Interpretation limits

This establishes agreement with a declared simulator and internally consistent reports. It does not validate real Binance matching, account tiers, funding-wallet priority, mark-price liquidation, bracket rules, partial fills, liquidity, latency or unknown intrabar paths. The selected grids are in-sample, and their maxima are not unbiased future-performance estimates. See [the full protocol](../migrations/validation-protocol.md).

At this numerical snapshot the references were retained. The subsequent approved cleanup is documented in [the removal record](../migrations/legacy-removal.md); the measured historical results above are unchanged. A release remains a separate action.
