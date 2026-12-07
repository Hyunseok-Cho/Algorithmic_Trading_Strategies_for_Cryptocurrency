# Production strategies

All 18 supported versions run through `engine.run_backtest`. Implementations use
`src/strategies/<family>/v1.py`, `v2.py`, etc. Each version has a validated parameter
schema, and a fresh strategy instance is constructed for every run. Runtime and
research jobs do not import retired source trees.

## Version behavior

| Family | Version | Entry and exit behavior |
| --- | --- | --- |
| RSI | V1 | RSI below 38 targets long; above 70 targets short. Threshold equality does nothing. |
| RSI | V2 | V1 signals plus fixed SL; TP forbidden. |
| RSI | V3 | V1 signals plus fixed SL and TP; no post-exit lock. |
| MACD | V1 | Histogram crosses from <= 0 to > 0 for long, or >= 0 to < 0 for short. No SL/TP. |
| MACD | V2 | V1 crossings plus SL; TP forbidden. |
| MACD | V3 | V1 crossings plus SL/TP; no post-exit lock. |
| RSI+MACD | V1 | Long requires RSI < lower and MACD > signal; short requires RSI > upper and MACD < signal. Opposite RSI independently exits. Reverse only when both opposite entry conditions hold. No SL/TP. |
| RSI+MACD | V2 | V1 signals plus SL; TP forbidden. |
| RSI+MACD | V3 | V1 signals plus SL/TP. |
| RSI+MACD | V4 | BTC perpetual only; common SL/optional TP or directional SL/TP. SL/TP locks the exited side until RSI leaves its entry band (long: >= lower; short: <= upper). The selected protocol uses both-side locks. |
| RSI+MACD | V5 | V4 with selectable lock sides (default `short_only`) and optional directional SL/TP. |
| RSI+MACD | V6 | V5 decisions with fee-adjusted 1x matched sizing. |
| Bollinger MR | V1 | Cross outside an outer band to enter; reach the middle band to exit. Choose rolling `dynamic` or entry-signal `fixed` middle. No SL/TP. |
| Bollinger MR | V2 | V1 entries; dynamic middle exits additionally require estimated net PnL >= 0. |
| Bollinger MR | V3 | Enter when the previous close was outside a nonflat band and the current close returns strictly inside, on the entry side of the middle. V2 exits; optional `short_exit_at_middle` bypasses the short net filter. |
| Bollinger MR | V4 | V3 with a short-only SL and a configurable count of fresh short entry signals skipped after a short stop. |
| Bollinger MR | V5 | V4 with fee-adjusted 1x matched sizing. |
| Bollinger MR | V6 | Long-only V3 with long SL (default 8%), skipped long signals after a stop (default 2), and 1x matched sizing. |

RSI defaults: period 14, lower 38, upper 70. Combined RSI uses `rsi_period`.
MACD defaults: fast 12, slow 26, signal 9. Bollinger defaults: period 20,
deviations 2, population variance. Indicators include the current completed close.
Direction mode translates disallowed opposite entries into exits where appropriate;
Bollinger entries only target an allowed side and never reverse an existing position.

## Configuration and execution

The 1,000 research YAMLs in `backtest_configs/<family>/<version>/` use 2024-01-01
inclusive to 2026-11-01 exclusive (UTC), 100 warmup bars, the common taker profile
and strict historical perpetual funding. Short offline CI windows are created by
test fixtures; they are not alternate production configuration dates.

Combined V4-V6 each have 15 selected cases: long-only, short-only and long-short
at leverage 1-5. Long protection is SL4/TP12; short protection is SL2/TP4.
V4 locks both directions; V5/V6 lock shorts only. V6 retains V5 decisions and
matches entry notional to the 1x baseline. The former V5 SL/TP/lock sweep is excluded.
Bollinger V1 has 16 dynamic and 16 fixed cases, each at 100% allocation. V2-V4
retain 100% allocation; matched sizing belongs to V5 and the separate V6 branch.

```python
from engine import run_backtest
from settings import load_config

config = load_config(
    "backtest_configs/macd/v3/fut_ls_2x_sl4_tp8.yaml",
    defaults_path="config/defaults.yaml",
)
# candles include the configured warmup; funding must match the funding policy.
result = run_backtest(config, candles, funding=funding)
```

Pass constructor parameters under `strategy_parameters`. Unknown parameters, invalid
periods, nonfinite values, and invalid version/protection combinations fail validation.
Bollinger V4/V5 require `short_stop_loss_pct`; `short_skip_signals` defaults to 0.
Their common `stop_loss_pct` and `take_profit_pct` must remain null. Bollinger V6
similarly uses `long_stop_loss_pct` and `long_skip_signals`, with common protection null.
Bollinger V2 onward uses a dynamic middle; `exit_middle: fixed` belongs to V1.

For combined V4-V6, directional protection requires both sides and both levels.
The selected V5/V6 long-short settings are:

```yaml
stop_loss_pct: null
take_profit_pct: null
strategy_parameters:
  reentry_lock: short_only
  directional_protection:
    long:
      stop_loss_pct: "4"
      take_profit_pct: "12"
    short:
      stop_loss_pct: "2"
      take_profit_pct: "4"
```

Directional protection cannot be mixed with common SL/TP. Without directional
protection, V4-V6 require common SL and permit an optional common TP.
`reentry_lock` accepts `none`, `long_only`, `short_only`, or `both`.
V4 has no selectable `reentry_lock` parameter: both sides are always locked after
SL/TP. Omit that key in V4 YAMLs. Its directional protection is an explicit new
extension. Before removal it was compared with a labelled legacy V5 both-lock
adapter; this is historical evidence, not an assertion that original V4 supported
asymmetric levels. Current research jobs perform report-integrity audits only.

## Engine integration and assumptions

The optional typed contracts in `strategies.base` provide configuration transformation,
per-side protection, and risk-exit notifications. The engine allows a configuration
transformer to change only `allocation_pct`, revalidates the transformed configuration,
and reports it as `result.config`. This prevents transformations of data windows or costs.

For combined V6 and Bollinger V5/V6, effective allocation replaces the YAML allocation:

```text
allocation_pct = 100 * (1 / leverage + fee_rate_open) / (1 + fee_rate_open)
```

This targets the same initial notional as a 100%-allocated 1x run, allowing for the
opening fee. It uses current cash at each entry, so different funding, liquidation,
and trading histories can still cause later results to diverge across leverage levels.

SL/TP are anchored to actual entry fills. The engine stores the selected per-position
stop and target, and uses the same initial stop for trade risk and R-multiple reporting.
Risk callbacks occur after closing the position and before the next completed-bar
decision. Liquidation does not activate the SL/TP reentry locks. Existing next-open
execution, gap handling, liquidation priority, costs, and funding assumptions still apply.

Bollinger V2+ estimates exit net PnL from the signal close, adverse exit slippage,
entry fees, exit fees, and funding. This is a signal filter: the next open can gap,
so a nonnegative estimate does not guarantee a profitable realized exit.
Fixed-middle targets are captured at the entry signal, before the next-open fill.
Band snapshots and defer/skip counters are available on an explicitly supplied strategy
instance; these diagnostics are also preserved in results and exported report bundles; see [reporting.md](reporting.md).

Incremental strategies ignore duplicate callbacks and reject decreasing history lengths.
The new MACD/combined/Bollinger strategies also reject a changed timestamp at the last
processed boundary. Skip counters consume only fresh qualifying entry signals, not every
bar. Catch-up updates never emit orders for historical bars. Minimum warmup is the RSI
period, MACD slow + signal - 1, their maximum for combined strategies, or the Bollinger
period. MACD crossings need the preceding warmed-up histogram.

## Validation

CI runs engine, strategy, and offline integration tests on Ubuntu and Windows. Coverage
includes every supported identity, parameter and protection contracts, exact thresholds,
MACD crossings, RSI-independent combined exits, fixed/dynamic Bollinger exit times,
net-exit estimation, lock/reset behavior, skip counting, directional SL/TP, risk callback
routing, entry-notional invariance for leverage 1 through 5, and a full one-month YAML
result serialization roundtrip for every version. Deterministic fixtures exercise trading
and account reconciliation; they do not claim historical numerical parity with the old
engines or replace validation on the complete research dataset. Historical parity
results are retained in the research documents; see [the removal record](../migrations/legacy-removal.md).
