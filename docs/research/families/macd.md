# MACD: version review

Source: final 1,000-case audited experiment, 2026-12-07. Return figures are net after modeled costs/funding. Best means highest in-sample return within this version; versions do not have equal search sizes or risk exposure. See the [comparison method](../strategy-comparison.md).

## Tested inputs

Values are observed sets, not a claim that every Cartesian combination exists. Shared profile: BTC hourly, 2024-01-01 through 2026-10-31, 100 warmup hours, initial equity 1,000 USDT.

V1 strategy parameters: `fast`: 12; `signal`: 9; `slow`: 26.

V2 strategy parameters: `fast`: 12; `signal`: 9; `slow`: 26.

V3 strategy parameters: `fast`: 12; `signal`: 9; `slow`: 26.

| Version | Cases | Market | Direction | Leverage | Common SL % | Common TP % |
|---|---|---|---|---|---|---|
| V1 | 6 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | none | none |
| V2 | 54 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | none |
| V3 | 54 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | 4, 6, 8, 10, 12, 14, 16, 18, 20 |

## Return distribution and selected configuration

| Version | Positive / cases | Return min % | Median % | Max % | Selected YAML |
|---|---|---|---|---|---|
| V1 | 0/6 | -100.00 | -99.99 | -91.28 | [spot_long_1x](../../../backtest_configs/macd/v1/spot_long_1x.yaml) |
| V2 | 0/54 | -100.00 | -99.99 | -91.12 | [spot_long_1x_sl4](../../../backtest_configs/macd/v2/spot_long_1x_sl4.yaml) |
| V3 | 0/54 | -100.00 | -99.99 | -90.61 | [spot_long_1x_sl4_tp8](../../../backtest_configs/macd/v3/spot_long_1x_sl4_tp8.yaml) |

## Highest-return case: equity, trades and costs

Equity, PnL, fees and signed funding are USDT; win rate and return are percentages. These rows describe each version's selected case, not all cases.

| Version | Profile | Effective alloc % | Equity | Net PnL | Trades | Win % | PF | Fees | Funding |
|---|---|---|---|---|---|---|---|---|---|
| V1 | spot / long_only / 1x | 100.00 | 87.21 | -912.79 | 948 | 30.59 | 0.73 | 826.43 | 0.00 |
| V2 | spot / long_only / 1x | 100.00 | 88.81 | -911.19 | 948 | 30.59 | 0.73 | 832.78 | 0.00 |
| V3 | spot / long_only / 1x | 100.00 | 93.92 | -906.08 | 948 | 30.59 | 0.74 | 860.78 | 0.00 |

## Highest-return case: risk

MDD, annualized account-return volatility, time exposure and liquidation rate are percentages. Sharpe, Sortino and mean R are dimensionless. R defined is the count of trades with an initial SL risk denominator.

| Version | MDD % | Vol % | Sharpe | Sortino | Exposure % | Liq % | Mean R | R defined |
|---|---|---|---|---|---|---|---|---|
| V1 | 92.15 | 32.80 | -2.46 | -3.47 | 49.77 | 0.00 | N/A | 0 |
| V2 | 92.00 | 32.81 | -2.44 | -3.44 | 49.76 | 0.00 | -0.06 | 948 |
| V3 | 91.54 | 32.54 | -2.40 | -3.38 | 49.34 | 0.00 | -0.06 | 948 |

## Interpretation

Keep market, direction, leverage and sizing fixed before attributing a difference to strategy logic. A high winning-trade fraction can coexist with a large drawdown or a few severe losses. Fees reflect realized turnover; funding is a signed cash flow, not an always-positive cost. Null risk ratios cannot be ranked as zero.

Full metric ranges for this family are in the local `outputs/final-validation/analysis/strategies/` files, and every configuration/metric is in `analysis/all_config_metrics.csv`. Recreate them with the commands in [the workflow](../../guides/research-workflow.md). This compact committed review does not duplicate large generated bundles.

MACD trades histogram sign crossings. Turnover and realized fees must be assessed together with gross PnL: reduced fees alone would not remove unfavorable price moves. The common spot V1 benchmark provides a fixed-risk comparison with the RSI and combined baselines.

For the common spot V1 case, realized gross PnL is -86.36 USDT, fees are 826.43 USDT and net PnL is -912.79 USDT over 948 completed trades. Spot funding is zero. This cost accounting should accompany any interpretation of the net return.
