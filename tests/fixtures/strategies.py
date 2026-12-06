"""Per-version fixtures for production strategy migration checks."""

from typing import Any

from data.validation import HOUR
from guardrails.models import BacktestConfig
from tests.fixtures.engine import perpetual
from tests.fixtures.market_data import START

VERSIONS = [
    (family, f"v{version}")
    for family, count in (("rsi", 3), ("macd", 3), ("rsi_macd", 6), ("bollinger_mr", 6))
    for version in range(1, count + 1)
]


def strategy_config(family: str, version: str, count: int = 100, **changes: Any) -> BacktestConfig:
    values: dict[str, Any] = dict(
        strategy_id=family, strategy_version=version, start_time=START + 4 * HOUR, warmup_bars=4
    )
    if family == "rsi":
        values["strategy_parameters"] = {"period": 2}
    elif family == "macd":
        values["strategy_parameters"] = {"fast": 2, "slow": 3, "signal": 2}
    elif family == "rsi_macd":
        values["strategy_parameters"] = {"rsi_period": 2, "fast": 2, "slow": 3, "signal": 2}
    else:
        parameters: dict[str, Any] = {"period": 4, "deviations": "1"}
        if version in ("v4", "v5"):
            parameters.update(short_stop_loss_pct="4", short_skip_signals=2)
        values["strategy_parameters"] = parameters
    if family != "bollinger_mr" and version != "v1":
        values["stop_loss_pct"] = "4"
        if version == "v3":
            values["take_profit_pct"] = "8"
    if family == "bollinger_mr" and version == "v6":
        values["direction_mode"] = "long_only"
    return perpetual(count, **(values | changes))
