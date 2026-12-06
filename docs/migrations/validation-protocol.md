# BTC taker backtest protocol

Evaluation: 2024-01-01 00:00 UTC inclusive to 2026-11-01 00:00 UTC exclusive.
October 31 is fully included. Scope: BTC spot and USDT perpetual, one-hour bars;
RSI, MACD, RSI+MACD and Bollinger mean reversion only.

## Fixed experiment

- 624 unique configurations; aliases retain every in-scope source setting.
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
python -m report_jobs.prepare_funding
python -m report_jobs.standardize_configs
python -m report_jobs.prepare_btc_data --output outputs/binance-taker-validation/data_snapshot.json
python -m report_jobs.validate_backtests --workers 8 --resume --output outputs/binance-taker-validation
python -m report_jobs.verify_bollinger_diagnostics --workers 4 --output outputs/binance-taker-validation
python -m report_jobs.analyze_validation --output outputs/binance-taker-validation
python -m report_jobs.summarize_taker --output outputs/binance-taker-validation
```

The candle audit is read-only unless `--sync` is explicitly added. Funding sync
upserts without deleting data. Re-running funding acquisition preserves an unchanged
pinned schedule; changed history fails for review. Use a fresh output root whenever
source code, fees, data or other experiment assumptions change. Resume only an
unchanged experiment. The initial `migrate_configs` command preserves the current
profile rather than recreating obsolete long-named files.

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
parity, including funding. This verifies implementation equivalence, not equality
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
