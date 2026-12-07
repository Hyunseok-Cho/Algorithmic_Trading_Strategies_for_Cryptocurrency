# Runtime experiment scope audit

Approved scope: BTC spot and USDT perpetual, one-hour bars; RSI, MACD, RSI+MACD and Bollinger mean reversion.
All execution settings use 2024-01-01 inclusive to 2026-11-01 exclusive (UTC), 100-hour warmup, the approved taker profile and historical perpetual funding.

## Scope decision

The user approved adding the missing RSI+MACD V5 grid and 64 supported historical Bollinger comparisons.
The canonical inventory grows from 965 to 2,827: 1,798 V5 cases and 64 Bollinger cases added.
Existing configurations are preserved. No ETH, SOL or Donchian configuration is added.

| Runtime source | Experiment | Coverage |
|---|---|---:|
| backend/scripts/run_backtest_batch.py | BTC RSI v1-v3 matrix | 286/286 |
| backend_dev/run_bollinger_skip_sweep.py | V4: directions 2 x leverage 5 x short SL 9 x skip 4 | 360/360 |
| backend_dev/run_v5_sweep.py | V5: leverage 5 x SL 9 x TP 10 x lock 4 | 1,800/1,800 |

V5 TP values are null or 4,6,8,10,12,14,16,18,20%; each is crossed with SL 2..10%.
Locks are none, short_only, long_only and both. The five directional-protection V5 cases are separate and retained.
The saved historical V5 CSV also has exactly 1,800 unique declared combinations.

## Batch overrides and historical evidence

The batch CLI discovers YAMLs and supports a Bollinger V1 fixed-middle override. Historical batch result requests were inspected rather than inferring inputs from report names.

| Historical batch | Source rows | Outcome |
|---|---:|---|
| bollinger_mr_v1 | 16 | covered: 16 |
| bollinger_mr_v1_allocation100 | 16 | covered: 16 |
| bollinger_mr_v1_fixed | 16 | covered: 16 |
| bollinger_mr_v1_fixed_allocation100 | 16 | covered: 16 |
| bollinger_mr_v2 | 16 | covered: 16 |
| bollinger_mr_v2_allocation100 | 16 | covered: 16 |
| bollinger_mr_v3 | 16 | covered: 16 |
| bollinger_mr_v3_allocation100 | 16 | covered: 16 |
| bollinger_mr_v4 | 18 | covered: 18 |
| bollinger_mr_v4_second_short_return | 18 | unsupported: 18 |
| bollinger_mr_v4_short_entry_cost_filter | 18 | unsupported: 18 |
| bollinger_mr_v5 | 10 | covered: 10 |
| bollinger_mr_v6 | 5 | covered: 5 |
| donchian_v1 | 16 | excluded: 16 |
| macd_v3 | 45 | covered: 45 |
| rsi_20240101_20261031 | 858 | covered: 286, excluded: 572 |
| rsi_macd_v1 | 5 | covered: 5 |
| rsi_macd_v2 | 45 | covered: 45 |
| rsi_macd_v3 | 45 | covered: 45 |

The 64 Bollinger additions comprise 12 V1 dynamic matched-allocation cases, 28 V1 fixed-middle cases, 12 V2 matched-allocation cases and 12 V3 matched-allocation cases.
Matched allocation retains the exact fee-adjusted percentage recorded in the source request; filenames use a short allocation label and YAML retains full precision.
V5/V6 strategies with built-in matched sizing are compared using effective sizing, so already-covered cases are not falsely added as duplicates.

## Explicit exclusions

- ETH/SOL RSI historical batch rows (572): outside BTC-only scope.
- Donchian historical batch rows (16): outside approved four-family scope.
- Bollinger V4 second_short_return prototype (18) and short_entry_cost_filter prototype (18): parameters are absent from the current V4 implementation and rejected by its schema. These are retired research branches, not silently mapped to standard V4. Reintroducing either requires a separately approved implementation/version.

Report readers and comparison builders do not define additional executable strategy inputs. Unit-test candle fixtures are not research experiments.
The current runtime entry points and available local historical batches have no remaining supported, in-scope configuration gaps after normalization.

## Evidence and reproduction

- Full per-source audit: outputs/schema3-validation/scope/scope_audit.json (ignored, reproducible).
- V5 historical evidence: Reports/RSI_MACD_V5_BTC_Futures/comparison.csv; 1,800 rows.
- Configuration lineage: docs/migrations/backtest-config-map.json and its small parts.

```powershell
python -m report_jobs.audit_research_scope
python -m report_jobs.audit_research_scope --materialize supported
python -m report_jobs.prepare_btc_data --output outputs/schema3-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --resume --output outputs/schema3-validation
python -m report_jobs.analyze_validation --output outputs/schema3-validation
python -m report_jobs.summarize_taker --output outputs/schema3-validation
```

Runtime-scope coverage and validation verdicts are separate: only the full schema-3 audit can mark the executed results validated.
Strategy comparison, final general documentation and legacy removal remain subsequent work; legacy code is kept as the reference for this stage.

Historical batch checks require the optional local legacy report artifacts; a clean checkout still checks the tracked runtime grids and committed YAML coverage. The complete historical audit evidence is retained in the ignored scope audit output.

## Completed schema-3 validation (2026-12-07)

The full audit passed for all 2,827 canonical configurations: 2,827 completed, 2,827 matched legacy references, zero failed latest records, zero differences and zero audit errors. All 489 Bollinger diagnostic comparisons passed. Supported in-scope gaps remaining: zero.

| Family | Configurations by version | Total |
|---|---|---:|
| RSI | V1: 16; V2: 135; V3: 135 | 286 |
| MACD | V1: 6; V2: 54; V3: 54 | 114 |
| RSI+MACD | V1: 6; V2: 54; V3: 54; V4: 13; V5: 1,805; V6: 6 | 1,938 |
| Bollinger | V1: 56; V2: 28; V3: 29; V4: 360; V5: 11; V6: 5 | 489 |

The shared snapshot contains 24,940 hourly candles per market (24,840 evaluation candles plus 100 warmup candles), and 3,105 historical perpetual funding events. The audit checks bundle checksums, applied configuration and identities, source and data fingerprints, typed report bindings and result invariants in addition to legacy parity.

- Legacy source SHA-256: `20cf0b77fa2e2003d6a9568a203ee57e7c98651a78c2520ba07b1c42ac8e3c79`.
- Current model SHA-256: `06129856e3b11c9272e2e3abbf56878fda32fee091a9d71e9f4b73ebe42c4223`.
- Validation code SHA-256: `1ff6a33f275eb778ab24777252900c06150e87ca79792fc4e16e5557d82faca2`.
- Full evidence: `outputs/schema3-validation/analysis/analysis.json` and `analysis.md`.
- All configuration metrics: `outputs/schema3-validation/analysis/all_config_metrics.csv`; per-version tables: `analysis/strategies/`.

Docker stopped during execution. After restoring the existing database, validated records were reused and pending configurations were retried. The append-only ledger retains connection-timeout attempts; the full audit uses each configuration's latest record, all of which passed. No data or legacy source was removed.

Local verification: 650 tests passed (18 deselected), static and type checks passed, and wheel/source-distribution builds succeeded. These are local results, not a claim that remote PR checks have run.

Parity establishes agreement with the retained implementation under the agreed simulation model; exchange execution approximations documented in the validation protocol still apply.
