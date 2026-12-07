# RSI+MACD: version review

Source: final 1,000-case audited experiment, 2026-12-07. Return figures are net after modeled costs/funding. Best means highest in-sample return within this version; versions do not have equal search sizes or risk exposure. See the [comparison method](../strategy-comparison.md).

## Tested inputs

Values are observed sets, not a claim that every Cartesian combination exists. Shared profile: BTC hourly, 2024-01-01 through 2026-10-31, 100 warmup hours, initial equity 1,000 USDT.

V1 strategy parameters: `fast`: 12; `lower`: "38"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

V2 strategy parameters: `fast`: 12; `lower`: "38"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

V3 strategy parameters: `fast`: 12; `lower`: "38"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

V4 strategy parameters: `directional_protection`: null, {"long":{"stop_loss_pct":"4","take_profit_pct":"12"},"short":{"stop_loss_pct":"2","take_profit_pct":"4"}}; `fast`: 12; `lower`: "38"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

V5 strategy parameters: `directional_protection`: null, {"long":{"stop_loss_pct":"4","take_profit_pct":"12"},"short":{"stop_loss_pct":"2","take_profit_pct":"4"}}; `fast`: 12; `lower`: "38"; `reentry_lock`: "short_only"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

V6 strategy parameters: `directional_protection`: null, {"long":{"stop_loss_pct":"4","take_profit_pct":"12"},"short":{"stop_loss_pct":"2","take_profit_pct":"4"}}; `fast`: 12; `lower`: "38"; `reentry_lock`: "short_only"; `rsi_period`: 14; `signal`: 9; `slow`: 26; `upper`: "70".

| Version | Cases | Market | Direction | Leverage | Common SL % | Common TP % |
|---|---|---|---|---|---|---|
| V1 | 6 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | none | none |
| V2 | 54 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | none |
| V3 | 54 | perpetual, spot | long_only, long_short | 1, 2, 3, 4, 5 | 2, 3, 4, 5, 6, 7, 8, 9, 10 | 4, 6, 8, 10, 12, 14, 16, 18, 20 |
| V4 | 15 | perpetual | long_only, long_short, short_only | 1, 2, 3, 4, 5 | 2, 4, none | 4, 12, none |
| V5 | 15 | perpetual | long_only, long_short, short_only | 1, 2, 3, 4, 5 | 2, 4, none | 4, 12, none |
| V6 | 15 | perpetual | long_only, long_short, short_only | 1, 2, 3, 4, 5 | 2, 4, none | 4, 12, none |

## Return distribution and selected configuration

| Version | Positive / cases | Return min % | Median % | Max % | Selected YAML |
|---|---|---|---|---|---|
| V1 | 1/6 | -100.00 | -76.62 | 30.27 | [spot_long_1x](../../../backtest_configs/rsi_macd/v1/spot_long_1x.yaml) |
| V2 | 2/54 | -99.72 | -67.61 | 6.68 | [spot_long_1x_sl4](../../../backtest_configs/rsi_macd/v2/spot_long_1x_sl4.yaml) |
| V3 | 3/54 | -99.72 | -70.19 | 4.69 | [spot_long_1x_sl4_tp8](../../../backtest_configs/rsi_macd/v3/spot_long_1x_sl4_tp8.yaml) |
| V4 | 6/15 | -82.71 | -14.28 | 10.16 | [fut_short_4x_sl2_tp4](../../../backtest_configs/rsi_macd/v4/fut_short_4x_sl2_tp4.yaml) |
| V5 | 7/15 | -76.33 | -0.95 | 10.16 | [fut_short_4x_sl2_tp4](../../../backtest_configs/rsi_macd/v5/fut_short_4x_sl2_tp4.yaml) |
| V6 | 15/15 | 4.14 | 4.50 | 8.83 | [fut_ls_1x_lsl4_ltp12_ssl2_stp4](../../../backtest_configs/rsi_macd/v6/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml) |

## Highest-return case: equity, trades and costs

Equity, PnL, fees and signed funding are USDT; win rate and return are percentages. These rows describe each version's selected case, not all cases.

| Version | Profile | Effective alloc % | Equity | Net PnL | Trades | Win % | PF | Fees | Funding |
|---|---|---|---|---|---|---|---|---|---|
| V1 | spot / long_only / 1x | 100.00 | 1302.75 | 302.75 | 70 | 70.00 | 1.20 | 182.10 | 0.00 |
| V2 | spot / long_only / 1x | 100.00 | 1066.76 | 66.76 | 100 | 56.00 | 1.04 | 201.40 | 0.00 |
| V3 | spot / long_only / 1x | 100.00 | 1046.92 | 46.92 | 100 | 56.00 | 1.03 | 198.53 | 0.00 |
| V4 | perpetual / short_only / 4x | 100.00 | 1101.61 | 101.61 | 28 | 57.14 | 1.10 | 104.37 | 25.64 |
| V5 | perpetual / short_only / 4x | 100.00 | 1101.61 | 101.61 | 28 | 57.14 | 1.10 | 104.37 | 25.64 |
| V6 | perpetual / long_short / 1x | 100.00 | 1088.28 | 88.28 | 127 | 55.91 | 1.04 | 125.28 | -32.09 |

## Highest-return case: risk

MDD, annualized account-return volatility, time exposure and liquidation rate are percentages. Sharpe, Sortino and mean R are dimensionless. R defined is the count of trades with an initial SL risk denominator.

| Version | MDD % | Vol % | Sharpe | Sortino | Exposure % | Liq % | Mean R | R defined |
|---|---|---|---|---|---|---|---|---|
| V1 | 39.85 | 29.26 | 0.47 | 0.66 | 33.68 | 0.00 | N/A | 0 |
| V2 | 26.21 | 23.75 | 0.21 | 0.30 | 28.22 | 0.00 | 0.04 | 100 |
| V3 | 26.21 | 23.13 | 0.19 | 0.26 | 27.47 | 0.00 | 0.03 | 100 |
| V4 | 38.55 | 28.19 | 0.26 | 0.38 | 3.50 | 0.00 | 0.09 | 28 |
| V5 | 38.55 | 28.19 | 0.26 | 0.38 | 3.50 | 0.00 | 0.09 | 28 |
| V6 | 27.48 | 24.22 | 0.24 | 0.34 | 30.46 | 0.00 | 0.04 | 127 |

## Interpretation

Keep market, direction, leverage and sizing fixed before attributing a difference to strategy logic. A high winning-trade fraction can coexist with a large drawdown or a few severe losses. Fees reflect realized turnover; funding is a signed cash flow, not an always-positive cost. Null risk ratios cannot be ranked as zero.

Full metric ranges for this family are in the local `outputs/final-validation/analysis/strategies/` files, and every configuration/metric is in `analysis/all_config_metrics.csv`. Recreate them with the commands in [the workflow](../../guides/research-workflow.md). This compact committed review does not duplicate large generated bundles.

V1-V3 test the entry filter and common protection. V4-V6 keep selected protection fixed: V4 locks longs and shorts, V5/V6 lock only shorts. Use the paired table in the main report to isolate the lock change; V6 changes effective allocation, so its leverage label alone is not a matched capital-exposure comparison.

V6's long-only, short-only and long-short returns are approximately 4.14%, 4.50% and 8.83%, respectively, at every leverage label. Matched sizing deliberately removes the growth in entry notional; tiny rounding differences do not establish that one leverage label performs better. Its 15/15 positive count should therefore be read as three directional paths repeated across sizing-equivalent settings. The selected long-short representative is 1x under the numerical-tie convention in the main report.

For the common spot V1 case, realized gross PnL is 484.85 USDT, fees are 182.10 USDT and net PnL is 302.75 USDT over 70 completed trades. Spot funding is zero. This cost accounting should accompany any interpretation of the net return.
