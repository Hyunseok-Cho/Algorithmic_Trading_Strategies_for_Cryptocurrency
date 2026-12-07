# Common backtest engine

The common engine connects validated configuration and stored data to all 18
strategy versions. It owns execution, portfolio accounting, fees, funding,
protection, liquidation and core risk metrics. The example below uses RSI V1;
the same API runs every registered strategy. For the complete DB-to-report
workflow, see [research-workflow.md](research-workflow.md).

## Run with stored data

From the repository root with the project installed and the ASFC tables populated:

```python
from dotenv import load_dotenv
from data import load_backtest_data
from database import DatabaseSettings, MarketDataRepository, build_engine, session_factory, transaction
from engine import run_backtest
from settings import load_config

load_dotenv(".env", override=False)  # Explicit local loading; environment variables take precedence.
config = load_config("backtest_configs/rsi/v1/spot_long_1x.yaml")
db_engine = build_engine(DatabaseSettings())
try:
    with transaction(session_factory(db_engine)) as session:
        candles, funding = load_backtest_data(MarketDataRepository(session), config)
    result = run_backtest(config, candles, funding=funding)
    print(result.summary.model_dump_json(indent=2))
finally:
    db_engine.dispose()
```

The configured evaluation range and all warmup candles must be stored first. Strict perpetual funding also needs the explicit expected event schedule, its source, and historical event mark prices. A fresh strategy is created automatically for each default run.

## RSI v1 behavior

- Wilder RSI defaults: period 14, lower 38, upper 70, preserving the original project rules.
- RSI below lower: target long, or close when short-only.
- RSI above upper: target short, or close when long-only.
- Equality produces no signal. The rule is a threshold condition, not a threshold crossing.
- Warmup updates the indicator without submitting orders. At least `period` warmup candles are required before the first evaluation candle.
- Repeated callbacks with the same completed history return no duplicate intent; backwards history and reused backtest instances are rejected.
- Version-specific RSIParameters rejects unknown keys and invalid periods/thresholds. RSI v1 rejects configured SL/TP to avoid changing its original rules. Later versions remain unimplemented.

## Execution order

For each evaluation candle:

1. Apply funding at its open to the carried position, before queued exits or entries.
2. Process known opening liquidation/SL/TP gaps on that position.
3. Execute the previous completed candle's intent at the current open. Reversal closes then reopens; repeated same-side targets do not pyramid. OPEN intents while holding do not reverse.
4. Check opening risk again for a new position, including the effect of entry slippage.
5. Apply intrabar funding, then inspect OHLC risk. Unknown intrabar ordering uses conservative liquidation > SL > TP priority, even if a different path could have reached a nearer stop first.
6. Optionally close at the final candle close, then record equity.
7. Deliver the completed history prefix to the strategy. Its next intent can execute only on the next candle; final-candle intents are not filled.

Warmup bars cannot create orders. Normal history indexing and slicing cannot expose future bars. Opening gaps fill at the actual open, including favorable TP gaps; intrabar risk fills use the trigger and are timestamped at candle end. Every fill receives adverse slippage and the applicable fee.

## Account and risk model

Sizing allocates the configured fraction of available cash, including entry fees in the budget. Perpetual notional is sized with the integer leverage converted through Decimal arithmetic. One isolated position is supported; spot is long-only at 1x. Partial closes release proportional collateral and accumulate into one completed trade with a quantity-weighted exit price. Every successful fill is separately recorded.

Positive funding is paid by longs and received by shorts. Strict funding requires exact schedule coverage and mark prices. In assume_zero mode completeness is not checked: supplied events are applied, with missing marks using the last completed close (or initial open). The data loader currently supplies no events in that mode, resulting in zero funding.

Liquidation uses trade OHLC and a flat maintenance/liquidation-fee model, not historical exchange risk tiers or mark-price candles. Liquidation fees are charged on exit. Exit proceeds cannot consume free cash outside isolated collateral; capped losses are exposed as raw price PnL plus a limited-loss adjustment. Exchange tick/lot/minimum-order rules are not modeled.

All engine arithmetic uses a local 50-digit, half-even Decimal context. Cash settles to 12 decimal places. Results expose a settlement residual to distinguish small rounding differences from economic PnL.

## Results

`BacktestResult` contains validated config, fills, completed trades, candle-close equity points, an optional open-position snapshot, assumptions, warnings, and basic performance metrics. Trade details include fees, funding, raw/capped PnL, duration, and exit reason. Summary metrics include ending equity, return, realized/unrealized PnL, fees/funding, drawdown, trade/fill counts, win rate, and profit factor.

Drawdown uses recorded close-equity points, not intrabar extremes. Win rate is undefined with no closed trades; profit factor is undefined with no losing trades and is returned as null instead of infinity. Unclosed positions are marked to market without assuming future exit fees. Annualized account volatility, Sharpe, time exposure, liquidation frequency, and per-trade initial risk/R are now included; see [risk-metrics.md](risk-metrics.md) for formulas, units, and null cases. Broader statistics and report files belong to subsequent reporting work. JSON serialization is supported now, but the engine does not write files automatically.

## Validation and CI

```powershell
python -m pytest tests/engine tests/strategies tests/integration
```

The **Engine and RSI v1** job tests the engine with scripted test-only signals to force fees, slippage, funding, partial closes, gaps, ambiguous risk events, liquidation, isolated loss caps, and reversals. These test signals are not additional production strategies. Actual RSI v1 tests verify spot/perpetual execution, costs, funding, and direction policies.

The representative integration test loads one month of BTC hourly configuration, supplies deterministic synthetic data plus warmup through the data repository interface, runs RSI v1, and verifies structured results and JSON roundtrip. It does not claim to be a live-market backtest or a completed CSV/Excel report. PostgreSQL coverage remains in the separate Data and PostgreSQL CI job.
