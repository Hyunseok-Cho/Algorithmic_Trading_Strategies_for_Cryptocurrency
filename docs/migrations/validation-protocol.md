# BTC research validation protocol

Evaluation: 2024-01-01 inclusive to 2026-11-01 exclusive (UTC), BTC spot and
USDT perpetual hourly candles. The approved inventory has 1,000 canonical YAMLs
across RSI, MACD, RSI+MACD and Bollinger mean reversion (18 versions).

## Current execution and audit mode

After legacy removal, current jobs use `audit_schema: 4` and
`validation_kind: report_integrity`. They execute only the production engine.
A passed audit checks output integrity and internal invariants; it does not claim
numerical agreement with a second implementation. The completed 1,000-case
schema-3 migration comparison is preserved in the [historical validation record](../research/final-validation.md).
See [legacy-removal.md](legacy-removal.md) for the pre-removal recovery revision.

## Fixed experiment

- 100 warmup hours beginning 2023-12-27 20:00 UTC; 24,840 evaluation hours.
- Initial equity: 1,000 USDT. Retain the YAML's market, direction, leverage and sizing.
- Spot taker fee 0.1%, perpetual taker fee 0.05% per fill, no BNB/VIP discounts.
  These are declared fixed research assumptions, not a historical account-tier audit.
- Slippage: 5 bps adversely per fill, separately from fees.
- Perpetual funding: strict, 3,105 historical settlement timestamps/rates and
  settlement mark prices. The exact-byte LF funding schedule is SHA-256 pinned.
  Rates and marks come from ASFC database records, not the timestamp file alone.
- RSI+MACD V4-V6: 15 cases each, directions long/short/long-short x leverage 1-5.
  Long SL4/TP12; short SL2/TP4. V4 locks both sides after SL/TP until RSI resets;
  V5/V6 lock shorts only. V6 applies matched-notional sizing.
- Bollinger V1: 16 dynamic and 16 fixed targets at 100% allocation. V2-V4 retain
  100% allocation; matched sizing belongs to V5 and the separate V6 long-only branch.
- Bollinger V4: 360 cases, short-only/long-short x leverage 1-5 x short SL2-10 x
  skipped short signals 0-3. Current YAMLs contain the entire approved grid.
- ETH, SOL, Donchian, retired prototypes and excluded parameter sweeps are outside scope.

## Reproduce current reports

Configure ASFC PostgreSQL and acquire data as described in the
[workflow](../guides/research-workflow.md), then use a new output root:

```powershell
python -m report_jobs.audit_research_scope --output outputs/research-scope
python -m report_jobs.prepare_btc_data --output outputs/research-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --output outputs/research-validation
python -m report_jobs.analyze_validation --output outputs/research-validation
python -m report_jobs.summarize_taker --output outputs/research-validation
```

The scope audit is read-only and needs no retired source or optional local reports.
Do not regenerate the committed YAMLs for an ordinary run. Explicit research
changes can be enrolled using `standardize_configs`, followed by scope review.
Data auditing is read-only unless `--sync` is explicitly added. Funding acquisition
upserts without deleting data and rejects changed pinned history for review.

`--strategy`/`--version` and `--representatives` create an explicit selected
execution inventory. All modes use `runs.jsonl`; selected success is not a full
1,000-case verdict. Use `--resume` only for unchanged inputs. A directory belonging
to schema 3 or another execution scope is rejected, preserving prior evidence.
Use a new directory after a code/configuration/data change.

## Authoritative integrity verdict

Only a full audit can set `validation_passed: true`. `--partial` is a progress
view with `audit_completed: false` and cannot be published. Required checks bind:

- exact expected scope and unique configuration identities;
- current model and auditor fingerprints, schema 4 and explicit validation kind;
- approved data windows/fingerprints and current source YAML bytes;
- typed result/summary/manifest identity, requested/effective configuration;
- the exact nine payload checksums plus manifest, including typed diagnostics;
- trade/fill links, trade/fee/daily PnL reconciliations and exported result details.

Resume accepts only the latest completed schema-4 record whose report remains
valid. Summary publication requires the current schema, kind, completed full audit
and matching model/auditor fingerprints. Old parity records are never relabelled as new
integrity checks. Historical provenance paths in the configuration map are labels,
not filesystem dependencies. Large generated results remain ignored.

## Numerical definitions and exchange limits

Hourly account returns use 8,760 periods/year for volatility/Sharpe/Sortino. These
intentionally differ from the former daily/365 definitions. Exposure, liquidation
rate and initial-risk/R metrics are checked with deterministic calculation tests;
see [risk-metrics.md](../guides/risk-metrics.md).

This is not a full exchange matching engine. Fees are quote-equivalent; lot/minimum
notional filters, partial fills, depth and latency are not simulated. Funding is
booked to position margin, rather than available futures balance first. Liquidation
uses trade OHLC and fixed maintenance/liquidation rates, not historical mark OHLC
and tier brackets. Hourly OHLC cannot resolve the actual intrabar liquidation/SL/TP
order. The documented conservative ordering and isolated-loss accounting remain
research approximations. The pre-removal official-source explanation is retained
at revision `6294016a`; these limits are unchanged by source cleanup.

Version maxima are in-sample selections from unequal grids, not evidence of future
performance. Compare matched market/direction/leverage/sizing and report risk,
fees and signed funding alongside return. Never tune the model to force a winner.
