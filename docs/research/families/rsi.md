# RSI: version review

Source: final 1,000-case audited experiment, 2026-12-07. Return figures are net after modeled costs/funding. Best means highest in-sample return within this version; versions do not have equal search sizes or risk exposure. See the [comparison method](../strategy-comparison.md).

## Tested inputs

Values are observed sets, not a claim that every Cartesian combination exists. Shared profile: BTC hourly, 2024-01-01 through 2026-10-31, 100 warmup hours, initial equity 1,000 USDT.

V1 strategy parameters: `lower`: "38"; `period`: 14; `upper`: "70".

V2 strategy parameters: `lower`: "38"; `period`: 14; `upper`: "70".

V3 strategy parameters: `lower`: "38"; `period`: 14; `upper`: "70".

| Version | Cases | Market | Direction | Leverage | Common SL % | Common TP % |
|---|---|---|---|---|---|---|
| V1 | 16 | perpetual, spot | long_only, long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V2 | 135 | perpetual | long_only, long_short, short_only | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | none |
| V3 | 135 | perpetual | long_only, long_short, short_only | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | 4, 6, 8, 10, 12, 14, 16, 18, 20 |

## Return distribution and selected configuration

| Version | Positive / cases | Return min % | Median % | Max % | Selected YAML |
|---|---|---|---|---|---|
| V1 | 2/16 | -100.00 | -98.97 | 21.05 | [spot_long_1x](../../../backtest_configs/rsi/v1/spot_long_1x.yaml) |
| V2 | 0/135 | -100.00 | -94.95 | -2.77 | [fut_long_1x_sl9](../../../backtest_configs/rsi/v2/fut_long_1x_sl9.yaml) |
| V3 | 0/135 | -100.00 | -96.08 | -2.77 | [fut_long_1x_sl9_tp18](../../../backtest_configs/rsi/v3/fut_long_1x_sl9_tp18.yaml) |

## Highest-return case: equity, trades and costs

Equity, PnL, fees and signed funding are USDT; win rate and return are percentages. These rows describe each version's selected case, not all cases.

| Version | Profile | Effective alloc % | Equity | Net PnL | Trades | Win % | PF | Fees | Funding |
|---|---|---|---|---|---|---|---|---|---|
| V1 | spot / long_only / 1x | 100.00 | 1210.51 | 210.51 | 141 | 62.41 | 1.07 | 375.89 | 0.00 |
| V2 | perpetual / long_only / 1x | 100.00 | 972.33 | -27.67 | 167 | 61.68 | 0.99 | 187.36 | -139.19 |
| V3 | perpetual / long_only / 1x | 100.00 | 972.33 | -27.67 | 167 | 61.68 | 0.99 | 187.36 | -139.19 |

## Highest-return case: risk

MDD, annualized account-return volatility, time exposure and liquidation rate are percentages. Sharpe, Sortino and mean R are dimensionless. R defined is the count of trades with an initial SL risk denominator.

| Version | MDD % | Vol % | Sharpe | Sortino | Exposure % | Liq % | Mean R | R defined |
|---|---|---|---|---|---|---|---|---|
| V1 | 48.51 | 39.25 | 0.37 | 0.52 | 66.12 | 0.00 | N/A | 0 |
| V2 | 50.20 | 39.40 | 0.17 | 0.24 | 65.97 | 0.00 | 0.01 | 167 |
| V3 | 50.20 | 39.40 | 0.17 | 0.24 | 65.97 | 0.00 | 0.01 | 167 |

## Interpretation

Keep market, direction, leverage and sizing fixed before attributing a difference to strategy logic. A high winning-trade fraction can coexist with a large drawdown or a few severe losses. Fees reflect realized turnover; funding is a signed cash flow, not an always-positive cost. Null risk ratios cannot be ranked as zero.

Full metric ranges for this family are in the local `outputs/final-validation/analysis/strategies/` files, and every configuration/metric is in `analysis/all_config_metrics.csv`. Recreate them with the commands in [the workflow](../../guides/research-workflow.md). This compact committed review does not duplicate large generated bundles.

V1 tests the unprotected RSI baseline; V2 adds SL and V3 adds TP=2xSL. Their larger futures grids can select different directions and leverage, so a change in maximum return alone does not establish that SL or TP improved a matched run. No-SL V1 R multiples are undefined.

For the common spot V1 case, realized gross PnL is 586.39 USDT, fees are 375.89 USDT and net PnL is 210.51 USDT over 141 completed trades. Spot funding is zero. This cost accounting should accompany any interpretation of the net return.
