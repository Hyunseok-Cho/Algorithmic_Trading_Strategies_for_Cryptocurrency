# BTC strategy comparison: final 1,000-case inventory

Historical pre-removal numerical snapshot. The recorded schema-3 results remain
valid evidence for that revision; current schema-4 tools audit report integrity
without executing retired engines. See [the removal record](../migrations/legacy-removal.md).

Research snapshot: 2026-12-07. Every included configuration completed and passed reference comparison and the full schema-3 audit. This report uses only `outputs/final-validation/`; earlier 2,827-case and both-lock V5/V6 batches are superseded.

## Experiment and interpretation

Evaluation: 2024-01-01 inclusive to 2026-11-01 exclusive (UTC), BTC hourly data, 100 warmup hours, 1,000 USDT initial equity. Spot fees are 0.1% and perpetual fees 0.05% per fill; modeled slippage is 5 bps per fill. Actual perpetual funding and historical settlement marks are included. Funding is signed: positive is received, negative is paid.

Version grids have different sizes and may mix markets, directions, leverage and sizing. Their maxima are descriptive in-sample selections, not a fair ranking of strategy skill. The controlled comparisons below hold the declared non-strategy inputs fixed. No out-of-sample or statistical-significance claim is made.

Figures are rounded to two decimals. Returns within 1e-8 percentage points of a maximum are treated as numerical ties for choosing a representative YAML, then ordered by canonical path. Exact raw values remain in the full CSV. A rounded -100.00% is not evidence of an exact zero balance or a liquidation; inspect the unrounded equity and liquidation counts.

## Main findings

- 59 of the 1,000 tested configurations have positive net return. This describes this chosen grid, not a probability of success or 1,000 independent experiments.
- In the common spot V1 comparison, RSI+MACD returns 30.27% versus RSI's 21.05%, with MDD 39.85% versus 48.51%. It completes 70 versus 141 trades and pays 182.10 versus 375.89 USDT in fees. The filter improves this particular sample's net result; that does not make it universally beneficial.
- The costed full-allocation spot hold benchmark returns 82.93%, above every selected spot strategy. Positive strategy return therefore does not imply excess return over holding; differences in exposure and risk must also be considered.
- All 114 standalone MACD configurations lose money. The common spot V1 case loses 86.36 USDT before fees and pays 826.43 USDT in fees, producing net PnL -912.79 USDT. Turnover magnifies the loss; fees are not its only source.
- Removing long reentry locks in combined V5 improves all ten long-containing V4/V5 pairs; the five short-only pairs are unchanged. V6's 15 positive cases repeat approximately the same notional exposure across leverage labels: there are three directional paths, not 15 independent confirmations of robustness.
- Bollinger fixed targets help the spot and 1x long-only futures V1 cases, but have higher return in only 2/16 matched pairs overall. The best Bollinger V4 case returns 20.36% with MDD 47.16%; the 360-case search contains only 15 profitable configurations.

## Distribution by version

Positive counts mean net return > 0 after modeled costs and funding. Return and MDD are percentages; MDD below belongs to the maximum-return case, not the minimum-MDD case.

| Family | Version | Cases | Positive | Return min | Median | Max | Max-case MDD | Full review |
|---|---|---|---|---|---|---|---|---|
| RSI | V1 | 16 | 2 | -100.00 | -98.97 | 21.05 | 48.51 | [Details](families/rsi.md) |
| RSI | V2 | 135 | 0 | -100.00 | -94.95 | -2.77 | 50.20 | [Details](families/rsi.md) |
| RSI | V3 | 135 | 0 | -100.00 | -96.08 | -2.77 | 50.20 | [Details](families/rsi.md) |
| MACD | V1 | 6 | 0 | -100.00 | -99.99 | -91.28 | 92.15 | [Details](families/macd.md) |
| MACD | V2 | 54 | 0 | -100.00 | -99.99 | -91.12 | 92.00 | [Details](families/macd.md) |
| MACD | V3 | 54 | 0 | -100.00 | -99.99 | -90.61 | 91.54 | [Details](families/macd.md) |
| RSI+MACD | V1 | 6 | 1 | -100.00 | -76.62 | 30.27 | 39.85 | [Details](families/rsi_macd.md) |
| RSI+MACD | V2 | 54 | 2 | -99.72 | -67.61 | 6.68 | 26.21 | [Details](families/rsi_macd.md) |
| RSI+MACD | V3 | 54 | 3 | -99.72 | -70.19 | 4.69 | 26.21 | [Details](families/rsi_macd.md) |
| RSI+MACD | V4 | 15 | 6 | -82.71 | -14.28 | 10.16 | 38.55 | [Details](families/rsi_macd.md) |
| RSI+MACD | V5 | 15 | 7 | -76.33 | -0.95 | 10.16 | 38.55 | [Details](families/rsi_macd.md) |
| RSI+MACD | V6 | 15 | 15 | 4.14 | 4.50 | 8.83 | 27.48 | [Details](families/rsi_macd.md) |
| Bollinger mean reversion | V1 | 32 | 2 | -100.00 | -99.93 | 21.53 | 53.00 | [Details](families/bollinger_mr.md) |
| Bollinger mean reversion | V2 | 16 | 1 | -100.00 | -100.00 | 19.91 | 51.77 | [Details](families/bollinger_mr.md) |
| Bollinger mean reversion | V3 | 17 | 2 | -100.00 | -100.00 | 19.54 | 49.82 | [Details](families/bollinger_mr.md) |
| Bollinger mean reversion | V4 | 360 | 15 | -100.00 | -98.93 | 20.36 | 47.16 | [Details](families/bollinger_mr.md) |
| Bollinger mean reversion | V5 | 11 | 3 | -50.41 | -48.85 | 20.36 | 47.16 | [Details](families/bollinger_mr.md) |
| Bollinger mean reversion | V6 | 5 | 0 | -39.09 | -39.09 | -39.09 | 51.50 | [Details](families/bollinger_mr.md) |

The highest return in this grid is 30.27% with MDD 39.85%, from RSI+MACD V1 [spot_long_1x](../../backtest_configs/rsi_macd/v1/spot_long_1x.yaml) (spot / long_only / 1x). Its selection from the full grid is not a recommendation or evidence of future performance.

## Common V1 spot benchmark

All rows use spot long-only, 1x leverage and 100% allocation. Bollinger's two exit targets are shown separately. RSI and RSI+MACD share the RSI period/thresholds; the latter also requires MACD entry direction. Profitability must be assessed under this costed period rather than copied from older runs.

| Family | Configuration | Return % | MDD % | Sharpe | Trades | Fees USDT | Exposure % | Hold % | Excess pp |
|---|---|---|---|---|---|---|---|---|---|
| RSI | [spot_long_1x](../../backtest_configs/rsi/v1/spot_long_1x.yaml) | 21.05 | 48.51 | 0.37 | 141 | 375.89 | 66.12 | 82.93 | -61.88 |
| MACD | [spot_long_1x](../../backtest_configs/macd/v1/spot_long_1x.yaml) | -91.28 | 92.15 | -2.46 | 948 | 826.43 | 49.77 | 82.93 | -174.21 |
| RSI+MACD | [spot_long_1x](../../backtest_configs/rsi_macd/v1/spot_long_1x.yaml) | 30.27 | 39.85 | 0.47 | 70 | 182.10 | 33.68 | 82.93 | -52.66 |
| Bollinger mean reversion | [spot_long_1x_dynamic](../../backtest_configs/bollinger_mr/v1/spot_long_1x_dynamic.yaml) | -77.31 | 78.94 | -1.73 | 474 | 554.77 | 27.13 | 82.93 | -160.24 |
| Bollinger mean reversion | [spot_long_1x_fixed](../../backtest_configs/bollinger_mr/v1/spot_long_1x_fixed.yaml) | 21.53 | 53.00 | 0.38 | 51 | 146.95 | 91.71 | 82.93 | -61.40 |

The hold benchmark is an unlevered long hold on the same trade-price data, using effective allocation and entry/exit fees/slippage, without funding or liquidation. All five spot rows use the same full allocation; this benchmark is not an alternative perpetual liquidation model.

In this spot V1 comparison, RSI+MACD minus RSI is 9.22 percentage points of return; completed trades are 70 versus 141. A MACD filter can change both missed opportunities and costs; it does not guarantee improvement.

## Bollinger V1: fixed versus dynamic

The 16 pairs have the same market/direction/leverage and full allocation; only the middle-band target differs. Fixed captures the entry-signal middle, while dynamic updates the middle at each completed bar.

Fixed has higher return in 2/16 pairs; median fixed-minus-dynamic return is -0.23 percentage points. This measures a target rule within this sample, not performance on unseen data.

| Market / direction / leverage | Dynamic return % | Fixed return % | Dynamic MDD % | Fixed MDD % |
|---|---|---|---|---|
| perpetual / long_only / 1x | -65.79 | 8.58 | 68.60 | 54.14 |
| perpetual / long_only / 2x | -90.03 | -98.27 | 91.52 | 99.73 |
| perpetual / long_only / 3x | -97.57 | -100.00 | 98.07 | 100.00 |
| perpetual / long_only / 4x | -99.51 | -100.00 | 99.64 | 100.00 |
| perpetual / long_only / 5x | -100.00 | -100.00 | 100.00 | 100.00 |
| perpetual / long_short / 1x | -91.68 | -98.97 | 92.27 | 99.30 |
| perpetual / long_short / 2x | -99.52 | -99.92 | 99.59 | 99.99 |
| perpetual / long_short / 3x | -99.98 | -100.00 | 99.99 | 100.00 |
| perpetual / long_short / 4x | -100.00 | -100.00 | 100.00 | 100.00 |
| perpetual / long_short / 5x | -100.00 | -100.00 | 100.00 | 100.00 |
| perpetual / short_only / 1x | -76.68 | -98.90 | 77.93 | 99.57 |
| perpetual / short_only / 2x | -95.65 | -100.00 | 96.10 | 100.00 |
| perpetual / short_only / 3x | -99.39 | -100.00 | 99.48 | 100.00 |
| perpetual / short_only / 4x | -99.94 | -100.00 | 99.96 | 100.00 |
| perpetual / short_only / 5x | -100.00 | -100.00 | 100.00 | 100.00 |
| spot / long_only / 1x | -77.31 | 21.53 | 78.94 | 53.00 |

## RSI+MACD V4-V6: selected protection and lock sides

All 15 profiles per version retain long SL4/TP12 and short SL2/TP4. V4 locks either exited side after SL/TP until RSI resets; V5 does not lock longs and locks only shorts. V6 retains V5 rules and matches entry notional to the 1x baseline. V4 directional protection is an explicit extension, checked against the labelled legacy V5 both-lock adapter.

| Direction / leverage | V4 return % | V5 return % | V5-V4 pp | V6 return % | V5 MDD % | V6 MDD % |
|---|---|---|---|---|---|---|
| long_only / 1x | -3.44 | 4.14 | 7.57 | 4.14 | 26.95 | 26.95 |
| long_only / 2x | -20.45 | -8.08 | 12.37 | 4.14 | 51.25 | 26.95 |
| long_only / 3x | -43.97 | -31.07 | 12.91 | 4.14 | 70.30 | 26.95 |
| long_only / 4x | -66.28 | -56.10 | 10.18 | 4.14 | 83.52 | 26.95 |
| long_only / 5x | -82.71 | -76.33 | 6.38 | 4.14 | 91.94 | 26.95 |
| long_short / 1x | 0.91 | 8.83 | 7.92 | 8.83 | 27.48 | 27.48 |
| long_short / 2x | -14.28 | -0.95 | 13.33 | 8.83 | 52.20 | 27.48 |
| long_short / 3x | -38.56 | -24.41 | 14.15 | 8.83 | 72.51 | 27.48 |
| long_short / 4x | -62.86 | -51.64 | 11.22 | 8.83 | 86.10 | 27.48 |
| long_short / 5x | -81.11 | -74.14 | 6.97 | 8.83 | 93.83 | 27.48 |
| short_only / 1x | 4.50 | 4.50 | 0.00 | 4.50 | 10.29 | 10.29 |
| short_only / 2x | 7.76 | 7.76 | 0.00 | 4.50 | 20.19 | 10.29 |
| short_only / 3x | 9.66 | 9.66 | 0.00 | 4.50 | 29.66 | 10.29 |
| short_only / 4x | 10.16 | 10.16 | 0.00 | 4.50 | 38.55 | 10.29 |
| short_only / 5x | 9.25 | 9.25 | 0.00 | 4.50 | 46.80 | 10.29 |

- long_only: removing long locks improves return in 5/5 cases, reduces it in 0/5, with 0 ties; median change 10.18 pp.
- short_only: removing long locks improves return in 0/5 cases, reduces it in 0/5, with 5 ties; median change 0.00 pp.
- long_short: removing long locks improves return in 5/5 cases, reduces it in 0/5, with 0 ties; median change 11.22 pp.

V6 sizing follows `100 * (1/leverage + opening_fee) / (1 + opening_fee)` percent. It is 100% at 1x and decreases at higher leverage. Equal leverage across V5 and V6 therefore does not mean equal exposure; differences in drawdown or return cannot be attributed to entry rules alone.

## Risk, costs and full detail

The family reviews show return distributions, configuration ranges, costs, trade counts, volatility, Sharpe/Sortino, exposure, liquidation rate and initial-risk R multiples for each version's highest-return case. N/A is an undefined metric, not zero. No-SL trades have no initial-risk denominator; R is not inferred from observed losses.

- [RSI](families/rsi.md)
- [MACD](families/macd.md)
- [RSI+MACD](families/rsi_macd.md)
- [Bollinger](families/bollinger_mr.md)

All 1,000 configurations and every result field remain in `outputs/final-validation/analysis/all_config_metrics.csv`; per-version distributions and full tables are regenerated by `python -m report_jobs.summarize_taker --output outputs/final-validation`. Every run retains trades, fills, hourly equity, daily statistics, diagnostics and the complete JSON/Excel bundle. Bulky reproducible outputs are intentionally not committed.

## Limits

This is one development sample used to choose parameters. Unequal search sizes, multiple comparisons and retrospective rule changes limit conclusions. Fees are a fixed declared taker scenario, not a historical account-tier reconstruction. Fixed slippage, trade-OHLC liquidation, fixed maintenance/liquidation rates, funding booked to position margin and unresolved intrabar ordering differ from actual exchange execution. See [the protocol](../migrations/validation-protocol.md) and [risk definitions](../guides/risk-metrics.md).

Implementation parity is agreement with the declared reference simulator, not proof of correct real-market execution. Next research should freeze the protocol and evaluate a separate chronological period; this report does not include that experiment.
