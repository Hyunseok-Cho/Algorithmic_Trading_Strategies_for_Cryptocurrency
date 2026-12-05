"""Stop-triggered skip counters consume actionable short entry events."""

from dataclasses import replace
from decimal import Decimal

import pytest

from backend_dev.strategies.bollinger_mr.v4 import UserStrategy
from backend_dev.tests.test_macd_dev import context
from trading_lab.domain.enums import SignalAction
from trading_lab.strategies.base import PositionView


@pytest.mark.parametrize("count", (0, 1, 2, 3))
def test_short_stops_skip_exactly_n_signals_and_allow_longs(count):
    strategy = UserStrategy(period=4, deviations="1", short_stop_loss_pct=2,
                            short_skip_signals=count)
    short = context([100, 100, 100, 120, 112])
    long = context([100, 100, 100, 80, 88])
    strategy.on_risk_exit("short", "stop_loss")
    for remaining in range(count, 0, -1):
        # A long signal and holding a long do not consume the short counter.
        assert strategy.on_bar(long).action is SignalAction.TARGET_LONG
        holding = replace(long, position=PositionView("long", Decimal(1), Decimal(100)))
        strategy.on_bar(holding)
        assert strategy.remaining_short_skips == remaining
        assert strategy.on_bar(short) is None
    assert strategy.on_bar(short).action is SignalAction.TARGET_SHORT
    assert strategy.skipped_short_signals == count
    strategy.on_risk_exit("short", "stop_loss")
    assert strategy.remaining_short_skips == count


def test_other_risk_exits_do_not_start_lock():
    strategy = UserStrategy(short_stop_loss_pct=2, short_skip_signals=3)
    strategy.on_risk_exit("long", "stop_loss")
    strategy.on_risk_exit("short", "liquidation")
    assert strategy.remaining_short_skips == 0


@pytest.mark.parametrize("value", (-1, True, 1.5, "2"))
def test_invalid_skip_count(value):
    with pytest.raises(ValueError):
        UserStrategy(short_stop_loss_pct=2, short_skip_signals=value)
