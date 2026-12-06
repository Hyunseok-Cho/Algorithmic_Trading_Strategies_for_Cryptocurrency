"""Offline YAML -> stored data -> RSI -> engine -> serialized result integration."""

import json
from decimal import Decimal
from pathlib import Path

from data import load_backtest_data
from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import Symbol
from guardrails.models import Candle
from settings import load_config
from tests.fixtures.market_data import MemoryRepository

ROOT = Path(__file__).resolve().parents[2]


def test_one_month_yaml_rsi_run_and_result_snapshot(tmp_path: Path) -> None:
    config = load_config(
        ROOT / "backtest_configs/rsi/v1/spot_long_only_1x_slnone_tpnone.yaml",
        defaults_path=ROOT / "config/defaults.yaml",
    )
    first = config.start_time - config.warmup_bars * HOUR
    count = (config.end_time - first) // HOUR
    bars = []
    for index in range(count):
        phase = index % 40
        price = Decimal(100 + (phase if phase < 20 else 40 - phase))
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
    repo = MemoryRepository()
    repo.store_candles(Symbol.BTC_SPOT, bars)
    candles, funding = load_backtest_data(repo, config)
    result = run_backtest(config, candles, funding=funding)
    assert len(result.equity_curve) == 745  # January 2024: 31 days * 24 hours + initial equity.
    assert result.equity_curve[0].time == config.start_time
    assert result.equity_curve[-1].time == config.end_time
    assert result.summary.trade_count > 0 and result.summary.total_fees > 0
    assert result.open_position is None
    assert result.summary.volatility_annual_pct is not None
    assert result.summary.sharpe_ratio is not None
    assert 0 < result.summary.market_exposure_pct <= 100
    assert result.summary.liquidation_rate_pct == 0
    assert all(t.r_multiple is None and t.initial_risk_amount is None for t in result.trades)
    assert abs(result.summary.settlement_residual) <= Decimal("1e-10")
    assert abs(
        sum((t.net_pnl for t in result.trades), Decimal(0)) - result.summary.net_pnl
    ) <= Decimal("1e-10")
    assert all(
        t.entry_time >= config.start_time and t.exit_time <= config.end_time for t in result.trades
    )
    path = tmp_path / "result.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert {
        "config",
        "summary",
        "trades",
        "fills",
        "equity_curve",
        "assumptions",
        "warnings",
    } <= payload.keys()
    assert type(result).model_validate_json(path.read_text(encoding="utf-8")) == result
