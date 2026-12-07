# Bollinger mean reversion: version review

Source: final 1,000-case audited experiment, 2026-12-07. Return figures are net after modeled costs/funding. Best means highest in-sample return within this version; versions do not have equal search sizes or risk exposure. See the [comparison method](../strategy-comparison.md).

## Tested inputs

Values are observed sets, not a claim that every Cartesian combination exists. Shared profile: BTC hourly, 2024-01-01 through 2026-10-31, 100 warmup hours, initial equity 1,000 USDT.

V1 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic", "fixed"; `period`: 20.

V2 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic"; `period`: 20.

V3 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic"; `period`: 20; `short_exit_at_middle`: false, true.

V4 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic"; `period`: 20; `short_exit_at_middle`: false; `short_skip_signals`: 0, 1, 2, 3; `short_stop_loss_pct`: "2", "3", "4", "5", "6", "7", "8", "9", "10".

V5 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic"; `period`: 20; `short_exit_at_middle`: false; `short_skip_signals`: 2; `short_stop_loss_pct`: "4", "8".

V6 strategy parameters: `deviations`: "2"; `exit_middle`: "dynamic"; `long_skip_signals`: 2; `long_stop_loss_pct`: "8"; `period`: 20; `short_exit_at_middle`: false.

| Version | Cases | Market | Direction | Leverage | Common SL % | Common TP % |
|---|---|---|---|---|---|---|
| V1 | 32 | perpetual, spot | long_only, long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V2 | 16 | perpetual, spot | long_only, long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V3 | 17 | perpetual, spot | long_only, long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V4 | 360 | perpetual | long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V5 | 11 | perpetual | long_short, short_only | 1, 2, 3, 4, 5 | none | none |
| V6 | 5 | perpetual | long_only | 1, 2, 3, 4, 5 | none | none |

## Return distribution and selected configuration

| Version | Positive / cases | Return min % | Median % | Max % | Selected YAML |
|---|---|---|---|---|---|
| V1 | 2/32 | -100.00 | -99.93 | 21.53 | [spot_long_1x_fixed](../../../backtest_configs/bollinger_mr/v1/spot_long_1x_fixed.yaml) |
| V2 | 1/16 | -100.00 | -100.00 | 19.91 | [spot_long_1x](../../../backtest_configs/bollinger_mr/v2/spot_long_1x.yaml) |
| V3 | 2/17 | -100.00 | -100.00 | 19.54 | [fut_long_1x](../../../backtest_configs/bollinger_mr/v3/fut_long_1x.yaml) |
| V4 | 15/360 | -100.00 | -98.93 | 20.36 | [fut_ls_1x_ssl8_skip2](../../../backtest_configs/bollinger_mr/v4/fut_ls_1x_ssl8_skip2.yaml) |
| V5 | 3/11 | -50.41 | -48.85 | 20.36 | [fut_ls_1x_ssl8](../../../backtest_configs/bollinger_mr/v5/fut_ls_1x_ssl8.yaml) |
| V6 | 0/5 | -39.09 | -39.09 | -39.09 | [fut_long_1x_lsl8](../../../backtest_configs/bollinger_mr/v6/fut_long_1x_lsl8.yaml) |

## Highest-return case: equity, trades and costs

Equity, PnL, fees and signed funding are USDT; win rate and return are percentages. These rows describe each version's selected case, not all cases.

| Version | Profile | Effective alloc % | Equity | Net PnL | Trades | Win % | PF | Fees | Funding |
|---|---|---|---|---|---|---|---|---|---|
| V1 | spot / long_only / 1x | 100.00 | 1215.33 | 215.33 | 51 | 98.04 | 1.30 | 146.95 | 0.00 |
| V2 | spot / long_only / 1x | 100.00 | 1199.13 | 199.13 | 108 | 99.07 | 1.30 | 305.59 | 0.00 |
| V3 | perpetual / long_only / 1x | 100.00 | 1195.41 | 195.41 | 149 | 99.33 | 1.32 | 201.49 | -130.73 |
| V4 | perpetual / long_short / 1x | 100.00 | 1203.63 | 203.63 | 297 | 95.96 | 1.12 | 379.28 | -47.87 |
| V5 | perpetual / long_short / 1x | 100.00 | 1203.63 | 203.63 | 297 | 95.96 | 1.12 | 379.28 | -47.87 |
| V6 | perpetual / long_only / 1x | 100.00 | 609.11 | -390.89 | 325 | 92.62 | 0.73 | 226.02 | -47.41 |

## Highest-return case: risk

MDD, annualized account-return volatility, time exposure and liquidation rate are percentages. Sharpe, Sortino and mean R are dimensionless. R defined is the count of trades with an initial SL risk denominator.

| Version | MDD % | Vol % | Sharpe | Sortino | Exposure % | Liq % | Mean R | R defined |
|---|---|---|---|---|---|---|---|---|
| V1 | 53.00 | 44.41 | 0.38 | 0.53 | 91.71 | 0.00 | N/A | 0 |
| V2 | 51.77 | 42.82 | 0.36 | 0.51 | 83.14 | 0.00 | N/A | 0 |
| V3 | 49.82 | 41.12 | 0.36 | 0.50 | 75.37 | 0.00 | N/A | 0 |
| V4 | 47.16 | 43.26 | 0.37 | 0.52 | 84.27 | 0.00 | -0.01 | 139 |
| V5 | 47.16 | 43.26 | 0.37 | 0.52 | 84.27 | 0.00 | -0.01 | 139 |
| V6 | 51.50 | 28.44 | -0.47 | -0.65 | 39.53 | 0.00 | -0.02 | 325 |

## Interpretation

Keep market, direction, leverage and sizing fixed before attributing a difference to strategy logic. A high winning-trade fraction can coexist with a large drawdown or a few severe losses. Fees reflect realized turnover; funding is a signed cash flow, not an always-positive cost. Null risk ratios cannot be ranked as zero.

Full metric ranges for this family are in the local `outputs/final-validation/analysis/strategies/` files, and every configuration/metric is in `analysis/all_config_metrics.csv`. Recreate them with the commands in [the workflow](../../guides/research-workflow.md). This compact committed review does not duplicate large generated bundles.

V1 compares fixed and dynamic targets with full allocation. V2 can defer center exits with negative estimated net PnL; that is not a realized-profit guarantee. V3 changes entry confirmation. V4 protects/skips shorts, V5 changes sizing, and V6 is a separate long-only V3 branch. It is not a linear upgrade of V5. The 360-case V4 grid also has a much larger selection opportunity than other versions.

The selected V4/V5 case has positive total return but mean R -0.01. This R statistic covers only the 139 protected trades out of 297 completed trades; unprotected long trades have no initial-SL risk denominator. It is not the mean R of the full account. V6 loses 39.09% despite a 92.62% winning-trade fraction, illustrating why win rate alone is insufficient.
