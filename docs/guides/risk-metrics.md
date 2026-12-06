# Risk metrics and conventions

These statistics use the simulated account after fees, slippage, funding, and the engine's isolated-loss accounting. They do not measure market-price volatility alone.

## Hourly account returns

For consecutive equity observations, `r[t] = equity[t] / equity[t-1] - 1`. Include all evaluation hours, including flat-position hours. Warmup is excluded. Require hourly spacing, at least two returns, and a positive starting equity for every return. A terminal -100% return is valid; subsequent returns from zero equity are undefined, so the full-period volatility/Sharpe become null with a warning rather than dropping those hours.

## Volatility

`volatility_annual_pct = sample_std(hourly_returns, ddof=1) * sqrt(8760) * 100`.

This uses sample standard deviation, unlike Bollinger's population standard deviation. Zero variation yields zero volatility; insufficient/undefined observations yield null. The 8760 factor is the fixed 365-day, 24-hour convention, including leap-year samples for consistency across experiments. `periods_per_year` records it in the summary.

## Sharpe ratio

`risk_free_rate_annual` is an effective annual fraction in the YAML configuration, default `0`. For example, `"0.03"` means 3% annually. It must be finite and greater than -1. Convert it geometrically:

`rf_hourly = (1 + rf_annual) ** (1/8760) - 1`

`sharpe_ratio = mean(hourly_returns - rf_hourly) / sample_std(hourly_returns, ddof=1) * sqrt(8760)`.

The constant benchmark does not change standard deviation. Sharpe is dimensionless, not a percentage. Zero standard deviation yields null rather than infinity. The benchmark is for reporting only; the engine does not credit interest to idle cash. Square-root annualization assumes uncorrelated returns and is a reporting convention, not a test of that assumption. Short and synthetic samples should not be read as evidence of stable annual performance.

Reference: [William F. Sharpe, The Sharpe Ratio (1994)](https://web.stanford.edu/~wfsharpe/art/sr/SR.htm).

## Market exposure

`market_exposure_pct = time_with_any_open_position / evaluation_duration * 100`.

Use the union of modeled holding periods. The engine allows one position, so completed trade durations plus any remaining open position suffice without overlapping reversal boundaries. A partial close remains exposed until the position is fully closed. This is time exposure, not allocation-weighted or leverage-weighted capital exposure. Opening-gap exits use the open timestamp; intrabar exits use the engine's approximated candle-end timestamp. No trades means 0% exposure.

## Liquidation rate

`liquidation_count` counts completed trades marked liquidated.

`liquidation_rate_pct = liquidation_count / completed_trade_count * 100`.

Partial closes do not create extra completed trades. With no completed trades, the percentage is undefined and null; the count is zero. This is a trade frequency, not the percentage of capital lost.

## Trade risk and R multiple

At entry, freeze the initial SL price and original full-position size:

- `initial_stop_price`: entry fill adjusted by configured SL percentage, down for longs and up for shorts.
- `initial_risk_amount = original_quantity * entry_fill_price * SL_pct / 100`.
- `initial_risk_equity_pct = initial_risk_amount / account_equity_before_entry * 100`.
- `r_multiple = completed_trade_net_pnl / initial_risk_amount`.

The numerator includes all trade fees, funding, exit slippage, and any loss-cap adjustment. The denominator is the original price-distance risk to the fixed SL, excluding hypothetical exit costs; it is not guaranteed maximum loss. Gaps and fees can produce losses below -1R, while liquidation/collateral caps may stop a trade before a distant SL. With leverage, raw planned SL risk as a percentage of account equity can exceed 100%; it is not a forecast of the isolated account's realized loss.

Partial closes retain the original risk denominator and aggregate into one completed trade. No SL means all four initial-risk/R fields are null, including RSI v1: do not invent risk from observed losses, maximum drawdown, TP, or liquidation distance. This is realized reward per unit of initial risk, not the planned TP/SL ratio. Only completed trades receive R multiples.

## Tests

`tests/engine/test_risk_metrics.py` contains hand-derived mean/variance references, geometric benchmark conversion, zero/insufficient equity cases, fixed time exposure, liquidation counts, and long/short/partial-trade initial-risk checks. The Engine and strategies CI jobs automatically includes these tests. The representative one-month RSI test continues to verify JSON roundtrip with the new fields.

Report-level Sortino, Calmar, daily aggregation and legacy statistics are documented in [reporting.md](reporting.md).
