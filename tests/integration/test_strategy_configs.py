"""One-month YAML runs for every migrated strategy version; no DB or network."""

from decimal import Decimal
from pathlib import Path

import pytest

from data.validation import HOUR
from engine import run_backtest
from guardrails.models import Candle
from settings import load_config
from tests.fixtures.strategies import VERSIONS

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("family,version", VERSIONS)
def test_one_month_yaml_strategy_result_roundtrip(family: str, version: str) -> None:
    path = next(
        path
        for path in (ROOT / "backtest_configs" / family / version).glob("*.yaml")
        if not path.name.startswith("migrated_")
    )
    config = load_config(path, defaults_path=ROOT / "config/defaults.yaml")
    first = config.start_time - config.warmup_bars * HOUR
    count = (config.end_time - first) // HOUR
    bars = []
    for index in range(count):
        phase = index % 80
        price = Decimal(100 + (phase if phase < 40 else 80 - phase))
        bars.append(
            Candle(
                time=first + index * HOUR,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=Decimal(1),
            )
        )
    result = run_backtest(config, bars)
    assert len(result.equity_curve) == 745
    assert result.equity_curve[-1].time == config.end_time
    assert result.open_position is None
    assert result.summary.volatility_annual_pct is not None
    assert abs(result.summary.settlement_residual) < Decimal("1e-9")
    assert type(result).model_validate_json(result.model_dump_json()) == result
