# Indicator calculations

The migrated indicators are pure incremental Decimal calculations. They do not read YAML, connect to exchanges or databases, create orders, or implement trading strategies. No code from the preserved migration backups is imported.

## Public API

```python
from decimal import Decimal
from indicators import EMA, MACD, BollingerBands, WilderRSI, bollinger_bands

rsi = WilderRSI(period=14)
ema = EMA(period=20)
macd = MACD(fast=12, slow=26, signal=9)
bands = BollingerBands(period=20, deviations=Decimal("2"))

for close in [Decimal("100"), Decimal("101"), Decimal("99")]:
    rsi_value = rsi.update(close)
    ema_value = ema.update(close)
    macd_value = macd.update(close)
    band_value = bands.update(close)
```

Each instance consumes one new sample per `update`. Feed closes chronologically and exactly once; an indicator does not deduplicate candle timestamps. Create a fresh instance for a separate run. `value` remains `None` until ready. `required_samples` is the minimum number of inputs for the first complete result.

| Indicator | First result | Calculation |
| --- | --- | --- |
| WilderRSI(N) | N+1 closes | SMA of the first N gains/losses, then Wilder smoothing |
| EMA(N) | N samples | SMA seed, then alpha = 2/(N+1) |
| MACD(fast, slow, signal) | slow + signal - 1 closes | Fast EMA minus slow EMA; signal is an SMA-seeded EMA of MACD |
| BollingerBands(N) | N closes | SMA middle, population variance divided by N, bands at middle +/- deviations * standard deviation |

Default RSI first returns at close 15; default MACD first returns at close 34; default Bollinger first returns at close 20. A strategy comparing previous and current bands may need an additional close. Strategy warmup and signal rules will be implemented separately.

## Conventions and validation

- Inputs must be finite Decimal instances. Parse external strings at the data boundary; integers, strings, booleans, and binary floats are rejected by indicator updates.
- RSI, MACD, and Bollinger closes must be positive. EMA accepts signed and zero values because MACD signal input can be negative.
- Periods are strict integers capped at 10000. EMA/MACD periods allow 1; RSI/Bollinger require at least 2. MACD requires fast < slow.
- All arithmetic runs in a local 50-digit Decimal context with ROUND_HALF_EVEN. The caller's precision and rounding are preserved.
- RSI uses 100 with gains and no losses, 0 with losses and no gains, and neutral 50 for an entirely flat history. These are the existing project conventions.
- Bollinger uses population standard deviation (`ddof=0`), not sample standard deviation. Flat windows produce identical middle/lower/upper bands.
- Deviations must be a positive finite Decimal. `bollinger_bands(closes, deviations)` accepts a complete explicitly selected window of 2 through 10000 closes. The rolling class includes the current close and discards samples older than its period.
- MACD returns an immutable MACDValue(macd, signal, histogram); Bollinger returns immutable Bands(middle, lower, upper). Invalid inputs are rejected before normal incremental state changes.

The RSI, EMA, MACD seeding formulas and Bollinger population-variance formula preserve the prior implementations. Bollinger now validates its own inputs and fixes precision locally rather than relying on its caller. The rolling Bollinger class is a new interface over the same window calculation. No alternative smoothing, signals, or strategy decisions are introduced.

## Tests and CI

```powershell
python -m pytest tests/indicators
```

Tests use hand-calculated references, edge cases, causal prefixes with different future prices, rejected-input state checks, and altered global Decimal contexts. The **Indicator calculations** Actions job runs them without a database or network. Add this job to required merge checks after its first successful run if desired.
