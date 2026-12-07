# Runtime experiment scope audit

This document preserves the pre-removal migration audit and its decision history.
Source/script paths below are historical provenance labels available at revision
`6294016a`, not current filesystem dependencies. Current auditing reads only the
committed inventory and YAMLs; see [legacy-removal.md](legacy-removal.md).


Approved scope: BTC spot and USDT perpetual, one-hour bars; RSI, MACD, RSI+MACD and Bollinger mean reversion.
All execution settings use 2024-01-01 inclusive to 2026-11-01 exclusive (UTC), 100-hour warmup, the approved taker profile and historical perpetual funding.

## Pre-removal full validation

The pre-removal 1,000-case inventory was freshly executed and fully audited on
2026-12-07: 1,000 completed and matched, zero failed records, differences or audit
errors; all 441 Bollinger diagnostic comparisons passed. Runtime-scope coverage
has zero missing supported inputs. See the [final validation record](../research/final-validation.md)
and [strategy comparison](../research/strategy-comparison.md). Evidence is under
`outputs/final-validation/` and `outputs/final-scope-audit/`. The selected-subset
and superseded historical runs below remain history, not the current full verdict.

## Scope decision

The current inventory contains 1,000 configurations. RSI+MACD V4/V5/V6 now use only the user-selected follow-up conditions, replacing their former 1,824 configurations with 45 cases. Other versions retain 955 configurations, including 16 Bollinger V1 fixed-middle cases at 100% allocation.
The initial audit also materialized 48 historical Bollinger V1-V3 matched-allocation comparisons. These were removed after the user clarified that the seminar's version definitions govern the research scope.
Source: Reports/Seminar_2026-11-23/output/Cryptocurrency_Strategies_Seminar_02_EN_13_Slides_Carbon_2026-12-03.pptx, slide 6 (local reference).

Bollinger V1 compares dynamic and entry-fixed middle-band exits at the same 100% allocation; V2-V4 also retain 100% allocation. Leverage-dependent matched sizing is introduced by V5 and also used by the separate V6 long-only branch. V1 filenames explicitly end in `_dynamic.yaml` or `_fixed.yaml`; redundant allocation labels have been removed. Each exit mode has one spot long-only case plus futures long-only, short-only and long-short cases at each leverage from 1 to 5 (16 per mode). V2-V6 inherit the dynamic-only middle-band parameter from V2.
No ETH, SOL or Donchian configuration is added. Legacy sources and presentation files are preserved.

| Runtime source | Experiment | Coverage |
|---|---|---:|
| backend/scripts/run_backtest_batch.py | BTC RSI v1-v3 matrix | 286/286 |
| backend_dev/run_bollinger_skip_sweep.py | V4: directions 2 x leverage 5 x short SL 9 x skip 4 | 360/360 |
| Selected RSI+MACD follow-up protocol | V4-V6: versions 3 x directions 3 x leverage 5 | 45/45 |
| backend_dev/run_v5_sweep.py | Historical V5 SL/TP/lock sweep | 1,800 excluded |

V4, V5 and V6 each contain five long-only cases (SL4/TP12), five short-only cases (SL2/TP4) and five long-short cases (long SL4/TP12 plus short SL2/TP4). Each direction covers leverage 1-5. V4 locks both sides after SL/TP until RSI resets. V5/V6 use `reentry_lock: short_only`: long reentries remain unlocked, while shorts wait for RSI reset. V6 retains matched-notional sizing. The research-scope filter excludes other SL/TP/lock combinations, although the strategy API continues to support them.

This explicitly extends V4 to accept asymmetric long-short protection; the retained legacy V4 only accepted common SL/TP. V4 and V5 differ in long reentry locking; V6 keeps V5 decisions and adjusts sizing. The V5 API still supports other lock modes, but those exploratory variants are outside this batch. The reference bridge labels directional V4 comparisons as `legacy_v5_both_locks_for_directional_v4`; that adapter applies only to V4, not the short-only V5/V6 references, and does not claim that asymmetric protection existed in original V4. Legacy sources are unchanged.

The saved historical V5 CSV contains 1,800 unique sweep combinations; this is historical evidence, not the current research inventory.

## Batch overrides and historical evidence

The batch CLI discovers YAMLs and supports a Bollinger V1 fixed-middle override. Historical batch result requests were inspected rather than inferring inputs from report names.

| Historical batch | Source rows | Outcome |
|---|---:|---|
| bollinger_mr_v1 | 16 | covered: 4; excluded sizing comparisons: 12 |
| bollinger_mr_v1_allocation100 | 16 | covered: 16 |
| bollinger_mr_v1_fixed | 16 | covered: 4; excluded sizing comparisons: 12 |
| bollinger_mr_v1_fixed_allocation100 | 16 | covered: 16 |
| bollinger_mr_v2 | 16 | covered: 4; excluded sizing comparisons: 12 |
| bollinger_mr_v2_allocation100 | 16 | covered: 16 |
| bollinger_mr_v3 | 16 | covered: 4; excluded sizing comparisons: 12 |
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

Only the 16 full-allocation V1 fixed-middle additions remain. The removed 48 comprise 12 V1 dynamic, 12 V1 fixed-middle, 12 V2 and 12 V3 matched-allocation cases. The scope auditor explicitly excludes these inputs before materialization, preventing their recreation.
V5/V6 strategies with built-in matched sizing are compared using effective sizing, so already-covered cases are not falsely added as duplicates.

| Current Bollinger version | Configurations |
|---|---:|
| V1 | 32 (16 dynamic, 16 fixed; all 100% allocation) |
| V2 | 16 |
| V3 | 17 |
| V4 | 360 |
| V5 | 11 |
| V6 | 5 |
| Total | 441 |

Earlier Bollinger-only correction verification: 216 report-job/configuration/strategy tests passed; static, formatting and type checks passed. At that stage, inventory paths and unique identities matched 2,779 YAMLs, no strategy calculation code changed and no new full batch was run. The later RSI+MACD scope correction and V4 extension supersede that inventory count.

## Explicit exclusions

- ETH/SOL RSI historical batch rows (572): outside BTC-only scope.
- Donchian historical batch rows (16): outside approved four-family scope.
- Historical Bollinger V1-V4 allocation overrides below/above 100%: outside the seminar's version definitions. This removes 48 previously materialized V1-V3 sizing comparisons; no V4 YAML needed removal.
- RSI+MACD V4-V6 configurations outside the fixed long SL4/TP12, short SL2/TP4, both-side V4 locks and short-only V5/V6 locks, including the former 1,800-case V5 sweep.
- Bollinger V4 second_short_return prototype (18) and short_entry_cost_filter prototype (18): parameters are absent from the current V4 implementation and rejected by its schema. These are retired research branches, not silently mapped to standard V4. Reintroducing either requires a separately approved implementation/version.

Report readers and comparison builders do not define additional executable strategy inputs. Unit-test candle fixtures are not research experiments.
The current runtime entry points and available local historical batches have no remaining supported, in-scope configuration gaps after normalization.

## Evidence and reproduction

- Historical per-source audit: outputs/final-scope-audit/scope_audit.json (ignored, reproducible).
- V5 historical evidence: Reports/RSI_MACD_V5_BTC_Futures/comparison.csv; 1,800 rows.
- Configuration lineage: docs/migrations/backtest-config-map.json and its small parts.

```powershell
python -m report_jobs.audit_research_scope --output outputs/research-scope
python -m report_jobs.prepare_btc_data --output outputs/research-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --output outputs/research-validation
python -m report_jobs.analyze_validation --output outputs/research-validation
python -m report_jobs.summarize_taker --output outputs/research-validation
```

Runtime-scope coverage and output verdicts are separate. Historical schema-3 parity belongs to the pre-removal revision; current full audits use schema-4 report integrity.
The comparison and final guides are complete, and legacy removal is documented in the removal record.

The historical batch audit required local legacy report artifacts. Current clean checkouts audit the committed 1,000-case inventory without those artifacts.

## Selected RSI+MACD follow-up verification (2026-12-07)

The earlier 45-case run under `outputs/selected-combined-followups/` used both-side locks in V5/V6 and is superseded by the short-only correction. Its identical V4/V5 results are not evidence for the intended version difference. Corrected verification evidence is recorded separately under `outputs/short-only-followups/`.

V4 directional cases use the labelled legacy V5 both-lock adapter described above; these test the new extension, not original asymmetric V4 behavior. V5/V6 references use their own retained implementations with `short_only`.

Corrected verification: V5/V6's 30 cases plus V4's 15 control cases were executed again against the BTC snapshot, and all 45 reference comparisons and per-version full schema-3 bundle audits passed with zero differences and zero audit errors. Evidence: `outputs/short-only-followups/{v4,v5,v6}/analysis/analysis.json`. V4 and V5 match in all five short-only runs but differ in all five long-only and all five long-short runs, confirming the intended effect of removing long reentry locks.

All 667 offline tests passed (18 integration/network tests deselected), including SL and TP exits for both V5/V6: longs remain eligible without an RSI reset, while shorts are blocked until RSI resets. Static/format checks and type checking of 113 source files passed. The scope audit covered all 45 selected cases, added zero configurations and found zero missing inputs. Total inventory remains 1,000 unique YAMLs. These focused checks do not claim a fresh full 1,000-case execution verdict or remote CI results.

## Historical schema-3 validation before scope correction (2026-12-07)

The earlier, broader 2,827-case inventory passed: 2,827 completed, 2,827 matched legacy references, zero failed latest records, zero differences and zero audit errors. All 489 Bollinger diagnostic comparisons passed. This is historical evidence, not a current 1,000-case validation verdict. The inventory, V4 asymmetric-protection support and validator fingerprint changed with the corrections; old execution inventories and summaries must not be presented as validation of the corrected scope. A fresh full audit requires a new execution output directory as shown above.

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
