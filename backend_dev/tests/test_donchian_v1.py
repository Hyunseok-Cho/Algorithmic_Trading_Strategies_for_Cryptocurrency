"""Causal channel thresholds, direction policies, and next-open execution."""

from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

import pytest
from trading_lab.backtesting.engine import run_engine
from trading_lab.domain.enums import DirectionMode, SignalAction
from trading_lab.interfaces.cli import load_request
from trading_lab.strategies.base import PositionView

from backend_dev.indicators.donchian import Channel, donchian_channel
from backend_dev.run_backtest import DEV_DIR, main
from backend_dev.strategies.donchian.v1 import UserStrategy
from backend_dev.tests.test_macd_dev import HOUR, START, candles, context, request


def test_channel_uses_wicks_and_midrange():
    assert donchian_channel(candles([100, 103, 95])) == Channel(
        Decimal("99.25"), Decimal("94.5"), Decimal(104)
    )
    with pytest.raises(ValueError):
        donchian_channel([])


@pytest.mark.parametrize("high,low", [("NaN", "1"), ("1", "2"), ("2", "0")])
def test_invalid_channel(high, low):
    bar = SimpleNamespace(high=Decimal(high), low=Decimal(low))
    with pytest.raises(ValueError):
        donchian_channel([bar])


@pytest.mark.parametrize("kwargs", [
    {"entry_period": True}, {"entry_period": 0}, {"exit_period": "10"},
    {"exit_period": 10001},
])
def test_invalid_periods(kwargs):
    with pytest.raises(ValueError):
        UserStrategy(**kwargs)


@pytest.mark.parametrize("price,mode,action", [
    (102, DirectionMode.LONG_ONLY, SignalAction.TARGET_LONG),
    (98, DirectionMode.SHORT_ONLY, SignalAction.TARGET_SHORT),
    (102, DirectionMode.SHORT_ONLY, None),
    (98, DirectionMode.LONG_ONLY, None),
    (101, DirectionMode.LONG_SHORT, None),  # equal to upper
    (99.5, DirectionMode.LONG_SHORT, None),  # equal to lower
])
def test_prior_window_strict_breakout_and_direction(price, mode, action):
    strategy = UserStrategy(4, 2)
    ctx = context([100] * 4 + [price], mode=mode)
    intent = strategy.on_bar(ctx)
    assert (intent.action if intent else None) == action
    assert strategy.on_bar(ctx) is None


def test_warmup_and_wick_only_breakout_do_not_trade():
    assert UserStrategy(4, 2).on_bar(context([100] * 4)) is None
    assert UserStrategy(4, 2).on_bar(context([100] * 4 + [102], trading=False)) is None
    # Current high=101.5 breaks the previous high=101, but close=100.5 does not.
    assert UserStrategy(4, 2).on_bar(context([100] * 4 + [100.5])) is None


@pytest.mark.parametrize("side,price,expected", [
    ("long", 99, SignalAction.CLOSE), ("short", 102, SignalAction.CLOSE),
    ("long", 99.5, None), ("short", 101, None),
    ("long", 102, None), ("short", 99, None),
])
def test_position_exits_only_on_opposite_channel(side, price, expected):
    ctx = replace(
        context([100] * 4 + [price]),
        position=PositionView(side, Decimal(1), Decimal(100)),
    )
    intent = UserStrategy(4, 2).on_bar(ctx)
    assert (intent.action if intent else None) == expected


@pytest.mark.parametrize("side,prices", [
    ("long", [100, 100, 100, 100, 103, 104, 105, 102, 101]),
    ("short", [100, 100, 100, 100, 97, 96, 95, 98, 99]),
])
def test_entry_and_exit_execute_next_open(side, prices):
    req = request(future=side == "short").model_copy(update={
        "strategy_id": "donchian",
        "direction_mode": DirectionMode.LONG_ONLY if side == "long" else DirectionMode.SHORT_ONLY,
    })
    strategy = UserStrategy(4, 2)
    account, _, _, _ = run_engine(req, candles(prices), strategy)
    (trade,) = account.trades
    assert trade.position_side == side
    assert trade.entry_time == START + 5 * HOUR
    assert trade.exit_time == START + 8 * HOUR
    assert trade.entry_price == prices[5]
    assert float(trade.exit_price) == pytest.approx(prices[8])
    assert trade.exit_reason == "signal"


def test_request_validation():
    strategy = UserStrategy(4, 2)
    with pytest.raises(ValueError, match="donchian/v1"):
        strategy.validate_request(request())
    req = request().model_copy(update={"strategy_id": "donchian"})
    strategy.validate_request(req)
    with pytest.raises(ValueError, match="warmup"):
        strategy.validate_request(req.model_copy(update={"warmup_bars": 3}))
    with pytest.raises(ValueError, match="TP/SL"):
        strategy.validate_request(req.model_copy(update={"stop_loss_pct": Decimal(2)}))


def test_config_matrix_and_runner(capsys):
    paths = sorted((DEV_DIR / "config/donchian/v1").glob("*.yaml"))
    assert len(paths) == 16
    matrix = set()
    for path in paths:
        req = load_request(path)
        assert main(["--config", str(path), "--check"]) == 0
        assert req.strategy_parameters == {"entry_period": 20, "exit_period": 10}
        assert req.warmup_bars == 20
        matrix.add((req.market_type.value, req.direction_mode.value, req.leverage))
    assert matrix == {("spot", "long_only", 1)} | {
        ("perpetual", direction, leverage)
        for direction in ("long_only", "short_only", "long_short")
        for leverage in range(1, 6)
    }
